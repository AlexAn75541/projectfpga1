`timescale 1ns/1ps
module tb_transport;
    localparam integer BIT_NS = 1085;
    localparam integer REC_LIMIT = 370;
    localparam [15:0] MIC = 16'hA563;
    reg clk = 0;
    always #5 clk = ~clk;
    reg rst_btn = 1, ptt_btn = 0, replay_btn = 0, uart_rxd = 1, mic_sd = 0;
    wire mic_sck, mic_ws, mic_lr, amp_bclk, amp_lrc, amp_din, amp_sd, uart_txd;
    wire [15:0] led;
    wire lcd_scl, lcd_sda;
    top #(.LCD_ENABLE(0), .DEBOUNCE_CLKS(10), .RECORD_MAX_SAMPLES(REC_LIMIT),
          .REPLY_TIMEOUT_SAMPLES(3200), .PLAY_GAP_SAMPLES(320),
          .PTT_WARMUP_SAMPLES(0), .POST_PLAY_QUIET_SAMPLES(0)) dut (
        .clk(clk), .rst_btn(rst_btn), .ptt_btn(ptt_btn), .mode_auto(1'b0), .replay_btn(replay_btn),
        .mic_sd(mic_sd), .uart_rxd(uart_rxd), .mic_sck(mic_sck), .mic_ws(mic_ws),
        .mic_lr(mic_lr), .amp_bclk(amp_bclk), .amp_lrc(amp_lrc), .amp_din(amp_din),
        .amp_sd(amp_sd), .uart_txd(uart_txd), .led(led), .lcd_scl(lcd_scl), .lcd_sda(lcd_sda)
    );

    integer slot = 31;
    reg channel = 1;
    reg [15:0] i2s_word, left_word;
    integer heard = 0;
    integer limit = 0;
    function automatic [15:0] sample_at(input integer n);
        sample_at = 16'(16'hD123 + n * 29);
    endfunction

    always @(negedge mic_sck) if (!rst_btn) begin
        #1;
        if (channel != mic_ws) begin
            channel = mic_ws;
            slot = 0;
        end else slot = slot + 1;
        if (slot >= 1 && slot <= 16) mic_sd = channel ? !MIC[16-slot] : MIC[16-slot];
        else mic_sd = 0;
    end
    always @(posedge amp_bclk) if (!rst_btn && slot >= 1 && slot <= 16) begin
        i2s_word = {i2s_word[14:0], amp_din};
        if (slot == 16) begin
            if (!amp_lrc) begin
                left_word = i2s_word;
                if (i2s_word !== 16'h0000) begin
                    if (heard >= limit || i2s_word !== sample_at(heard))
                        $fatal(1, "I2S sample #%0d got %04x expected %04x, limit %0d",
                               heard, i2s_word, sample_at(heard), limit);
                    heard = heard + 1;
                end
            end else if (i2s_word !== left_word) $fatal(1, "Right channel differs from left");
        end
    end

    function automatic [15:0] crc_byte(input [15:0] base, input [7:0] octet);
        reg [15:0] c;
        integer k;
        begin
            c = base ^ {octet, 8'h00};
            for (k = 0; k < 8; k = k + 1)
                if (c[15]) c = (c << 1) ^ 16'h1021;
                else c = c << 1;
            crc_byte = c;
        end
    endfunction

    reg [7:0] host_payload [0:511];
    reg [15:0] host_crc;
    task automatic put_byte(input [7:0] b);
        integer i;
        begin
            uart_rxd = 0;
            #(BIT_NS);
            for (i = 0; i < 8; i = i + 1) begin
                uart_rxd = b[i];
                #(BIT_NS);
            end
            uart_rxd = 1;
            #(BIT_NS);
        end
    endtask
    task automatic body_byte(input [7:0] b);
        begin
            put_byte(b);
            host_crc = crc_byte(host_crc, b);
        end
    endtask
    task automatic send_frame(input [7:0] kind, t, input [15:0] s, n, input corrupt);
        integer i;
        begin
            put_byte(8'hA5);
            put_byte(8'h5A);
            host_crc = 16'hFFFF;
            body_byte(kind);
            body_byte(t);
            body_byte(s[7:0]);
            body_byte(s[15:8]);
            body_byte(n[7:0]);
            body_byte(n[15:8]);
            for (i = 0; i < n; i = i + 1) body_byte(host_payload[i]);
            put_byte(host_crc[7:0] ^ {7'b0, corrupt});
            put_byte(host_crc[15:8]);
        end
    endtask
    task automatic get_byte(output reg [7:0] b);
        integer i;
        begin
            @(negedge uart_txd);
            #(BIT_NS / 2);
            if (uart_txd !== 0) $fatal(1, "UART false start");
            for (i = 0; i < 8; i = i + 1) begin
                #(BIT_NS);
                b[i] = uart_txd;
            end
            #(BIT_NS);
            if (uart_txd !== 1) $fatal(1, "UART invalid stop");
        end
    endtask
    reg [7:0] board_frame [0:521];
    integer rec_starts = 0, rec_ends = 0, rec_samples = 0, next_rec_seq = 1;
    integer acks = 0, starts = 0, faults = 0, replay_reqs = 0;
    reg [7:0] turn, last_fault;
    reg [15:0] expected_ack;
    reg ack_expected = 0;
    reg allow_started = 0;
    integer j, play_first;
    time not_before_ack = 0;
    integer nbytes;
    reg [15:0] board_seq, board_crc;
    initial begin
        wait (!rst_btn);
        forever begin
            for (j = 0; j < 8; j = j + 1) get_byte(board_frame[j]);
            if ({board_frame[0], board_frame[1]} !== 16'hA55A) $fatal(1, "Bad sync");
            nbytes = int'({board_frame[7], board_frame[6]});
            if (nbytes > 512) $fatal(1, "Bad TX length %0d", nbytes);
            for (j = 8; j < 10 + nbytes; j = j + 1) get_byte(board_frame[j]);
            board_crc = 16'hFFFF;
            for (j = 2; j < 8 + nbytes; j = j + 1) board_crc = crc_byte(board_crc, board_frame[j]);
            if (board_crc !== {board_frame[9+nbytes], board_frame[8+nbytes]})
                $fatal(1, "Bad TX CRC");
            board_seq = {board_frame[5], board_frame[4]};
            if (board_frame[2] != 1 && board_frame[2] != 8 && board_frame[3] !== turn)
                $fatal(1, "Wrong turn");
            case (board_frame[2])
                1: begin
                    if (board_seq != 0 || nbytes != 0) $fatal(1, "REC_START header");
                    if (rec_starts != 0 && board_frame[3] !== turn + 8'd1) $fatal(1, "Turn did not increment");
                    turn = board_frame[3];
                    next_rec_seq = 1;
                    rec_samples = 0;
                    rec_starts = rec_starts + 1;
                end
                2: begin
                    if (board_seq != next_rec_seq || nbytes < 2 || nbytes[0]) $fatal(1, "REC_PCM header");
                    for (j = 8; j < 8 + nbytes; j = j + 2)
                        if ({board_frame[j+1], board_frame[j]} !== MIC) $fatal(1, "REC_PCM sample");
                    next_rec_seq = next_rec_seq + 1;
                    rec_samples = rec_samples + nbytes/2;
                end
                3: begin
                    if (board_seq != next_rec_seq || nbytes != 0) $fatal(1, "REC_END header");
                    rec_ends = rec_ends + 1;
                end
                4: begin
                    if (board_seq != 0 || nbytes != 1) $fatal(1, "STATUS header");
                    last_fault = board_frame[8];
                    faults = faults + 1;
                end
                5: begin
                    if (!ack_expected || board_seq !== expected_ack || nbytes != 0 || $time < not_before_ack)
                        $fatal(1, "Unexpected/early ACK seq %0d at %0t", board_seq, $time);
                    ack_expected = 0;
                    acks = acks + 1;
                end
                6: begin
                    if (!allow_started || board_seq != 0 || nbytes != 0)
                        $fatal(1, "Unexpected PLAY_STARTED");
                    // The entire ACK/started frame takes longer than the I2S MSB-to-LSB interval.
                    if (heard <= play_first) $fatal(1, "PLAY_STARTED preceded audio delivery");
                    allow_started = 0;
                    starts = starts + 1;
                end
                8: begin
                    if (board_seq != 0 || nbytes != 0) $fatal(1, "REPLAY_REQ header");
                    replay_reqs = replay_reqs + 1;
                end
                default: $fatal(1, "Unknown TX type %x", board_frame[2]);
            endcase
        end
    end

    integer lcd_writes = 0, lcd_commits = 0;
    always @(posedge clk) begin
        if (dut.text_write) begin
            if (dut.text_commit || dut.text_length != 192 || dut.text_index != lcd_writes ||
                dut.text_byte !== (8'h20 + 8'(lcd_writes % 95))) $fatal(1, "LCD staging mismatch");
            lcd_writes = lcd_writes + 1;
        end
        if (dut.text_commit) begin
            if (lcd_writes != 192 || lcd_commits != 0) $fatal(1, "LCD commit before staging");
            lcd_commits = lcd_commits + 1;
        end
    end

    task automatic fill_pcm(input integer base, count);
        integer k;
        reg [15:0] word;
        begin
            for (k = 0; k < count; k = k + 1) begin
                word = sample_at(base + k);
                host_payload[2*k] = word[7:0];
                host_payload[2*k+1] = word[15:8];
            end
        end
    endtask
    task automatic play_packet(input [7:0] kind, input [15:0] seq, size,
                               input integer min_delay_after_send);
        begin
            expected_ack = seq;
            ack_expected = 1;
            not_before_ack = $time + (10 + int'(size))*10*BIT_NS + min_delay_after_send;
            send_frame(kind, turn, seq, size, 0);
            wait (!ack_expected);
        end
    endtask
    task automatic short_record;
        integer target;
        begin
            target = rec_ends + 1;
            wait (led[2:0] == 0);
            #(BIT_NS); // Finish the last TX stop bit before rearming PTT.
            ptt_btn = 1;
            #180000;
            ptt_btn = 0;
            wait (rec_ends == target);
            if (rec_samples < 2 || rec_samples > 4) $fatal(1, "Short REC length %0d", rec_samples);
        end
    endtask

    integer i;
    initial begin
        #200;
        rst_btn = 0;
        #200;
        if (mic_lr !== 0 || amp_sd !== 1 || lcd_scl !== 1'bz || lcd_sda !== 1'bz)
            $fatal(1, "Unexpected top-level pins");
        ptt_btn = 1;
        #40;
        ptt_btn = 0;
        #3000;
        if (led[0] || rec_starts) $fatal(1, "PTT glitch armed a turn");

        ptt_btn = 1;
        wait (rec_samples == 256);
        if (!ptt_btn || rec_ends) $fatal(1, "Full REC_PCM not sent during capture");
        wait (rec_ends == 1);
        if (rec_samples != REC_LIMIT || next_rec_seq != 3) $fatal(1, "REC did not drain tail at limit");
        // A stale turn must not stage LCD content or affect the live turn.
        host_payload[0] = 8'h41;
        send_frame(8'h11, turn - 8'd1, 0, 1, 0);
        for (i = 0; i < 192; i = i + 1) host_payload[i] = 8'h20 + 8'(i % 95);
        send_frame(8'h11, turn, 0, 192, 0);
        wait (lcd_commits == 1);
        for (i = 0; i < 6; i = i + 1) begin
            fill_pcm(i*256, 256);
            // Enable the external sample checker only after the first packet has ACKed.
            if (i == 1) begin
                limit = 1536;
                allow_started = 1;
                play_first = heard;
            end
            play_packet(8'h12, 16'(i+1), 512, i == 5 ? 1000000 : 0);
            if (i == 0 && (heard || starts)) $fatal(1, "Playback below prefill");
        end
        play_packet(8'h13, 7, 0, 0);
        wait (heard == 1536 && starts == 1 && led[2:0] == 0);
        #120000;
        if (rec_starts != 1) $fatal(1, "Held PTT retriggered after elapsed recording limit");
        ptt_btn = 0;
        #3000;

        short_record();
        heard = 0;
        limit = 0;
        fill_pcm(0, 3);
        play_packet(8'h12, 1, 6, 0);
        #130000;
        if (heard || starts != 1) $fatal(1, "Short playback began before PLAY_END");
        limit = 3;
        play_first = heard;
        allow_started = 1;
        play_packet(8'h13, 2, 0, 0);
        wait (heard == 3 && starts == 2 && led[2:0] == 0);

        short_record();
        fill_pcm(0, 3);
        send_frame(8'h12, turn, 1, 6, 1);
        wait (faults == 1 && led[2:0] == 0);
        if (last_fault != 2 || heard != 3 || !led[3]) $fatal(1, "Corrupt frame changed playback");

        short_record();
        send_frame(8'h12, turn, 2, 6, 0);
        wait (faults == 2 && led[2:0] == 0);
        if (last_fault != 2 || heard != 3) $fatal(1, "Out-of-order frame changed playback");

        short_record();
        play_packet(8'h12, 1, 6, 0);
        wait (faults == 3 && led[2:0] == 0);
        if (last_fault != 3 || heard != 3) $fatal(1, "Missing PLAY_END did not time out");

        short_record();
        send_frame(8'h14, turn, 0, 0, 0);
        wait (led[2:0] == 0);
        if (faults != 3 || acks != 10 || starts != 2 || rec_ends != 6 || lcd_commits != 1)
            $fatal(1, "Unexpected totals: faults=%0d ACKs=%0d starts=%0d REC ends=%0d LCD=%0d",
                   faults, acks, starts, rec_ends, lcd_commits);

        // Test SET_MODE (host override -> PTT), REPLAY_REQ via BTNR, and host-initiated PLAY_START.
        wait (led[4] == 1);
        host_payload[0] = 8'h02;
        send_frame(8'h15, 8'd0, 0, 1, 0);
        #5000;
        if (!dut.session.host_mode_en || dut.session.host_auto_mode)
            $fatal(1, "SET_MODE did not latch PTT host override");
        replay_btn = 1;
        #400;
        replay_btn = 0;
        wait (replay_reqs == 1);

        turn = turn + 8'd1;
        expected_ack = 0;
        ack_expected = 1;
        not_before_ack = $time;
        send_frame(8'h16, turn, 0, 0, 0);
        wait (!ack_expected);
        heard = 0;
        fill_pcm(0, 3);
        play_packet(8'h12, 1, 6, 0);
        limit = 3;
        play_first = heard;
        allow_started = 1;
        play_packet(8'h13, 2, 0, 0);
        wait (heard == 3 && starts == 3 && led[2:0] == 0);
        $display("tb_transport PASS");
        $finish;
    end
    initial #180000000
        $fatal(1, "Transport watchdog: REC starts=%0d ends=%0d samples=%0d ACKs=%0d heard=%0d starts=%0d faults=%0d LCD=%0d LED=%b",
               rec_starts, rec_ends, rec_samples, acks, heard, starts, faults, lcd_commits, led);
endmodule
