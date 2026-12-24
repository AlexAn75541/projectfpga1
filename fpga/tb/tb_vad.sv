`timescale 1ns/1ps
module tb_vad;
    reg clk = 0;
    always #5 clk = !clk;
    reg rst = 1, mic_valid = 0, abort_valid = 0, ptt_btn = 0;
    reg [15:0] mic_sample = 0;
    wire tx_valid;
    wire [7:0] tx_type, turn, tx_data;
    wire [15:0] tx_seq;
    wire [9:0] tx_len;
    wire [4:0] led;
    reg [9:0] remaining = 0;
    reg [8:0] index = 0;
    wire tx_ready = remaining == 0;
    vb_session #(.DEBOUNCE_CLKS(2), .PTT_WARMUP_SAMPLES(4), .POST_PLAY_QUIET_SAMPLES(0)) dut (
        .clk(clk), .rst(rst), .ptt_btn(ptt_btn), .mode_auto(1'b1), .replay_btn(1'b0),
        .mic_sample(mic_sample), .mic_valid(mic_valid), .play_req(1'b0), .play_sample(),
        .rx_valid(abort_valid), .rx_bad(1'b0), .rx_saved(1'b0), .rx_ascii(1'b0),
        .rx_type(8'h14), .rx_turn(turn), .rx_seq(16'd0), .rx_len(16'd0),
        .rx_hold(), .rx_index(), .rx_data(8'h00),
        .tx_valid(tx_valid), .tx_ready(tx_ready), .tx_type(tx_type), .tx_seq(tx_seq),
        .tx_len(tx_len), .turn(turn), .tx_index(index), .tx_data(tx_data), .tx_take(!tx_ready),
        .text_write(), .text_commit(), .text_index(), .text_byte(), .text_length(), .led(led)
    );

    integer starts = 0, ends = 0, samples = 0, voice_samples = 0, warmups = 0;
    reg [7:0] low_byte;
    reg [15:0] word_sample;
    always @(posedge clk) if (!rst) begin
        if (tx_valid && tx_ready) begin
            case (tx_type)
                1: starts = starts + 1;
                2: begin
                    remaining <= tx_len;
                    index <= 0;
                end
                3: ends = ends + 1;
                7: warmups = warmups + 1;
                default: $fatal(1, "Unexpected VAD transport type %0d", tx_type);
            endcase
        end else if (!tx_ready) begin
            remaining <= remaining - 1'b1;
            index <= index + 1'b1;
            if (!index[0]) low_byte = tx_data;
            else begin
                word_sample = {tx_data, low_byte};
                if (samples == 0 && word_sample !== 16'd200)
                    $fatal(1, "Missing quiet audio in pre-roll");
                if (word_sample == 16'd4200 || word_sample == 16'(-3800)) voice_samples = voice_samples + 1;
                samples = samples + 1;
            end
        end
    end

    task automatic feed(input [15:0] sample);
        begin
            @(negedge clk);
            mic_sample = sample;
            mic_valid = 1;
            @(negedge clk);
            mic_valid = 0;
            repeat (14) @(negedge clk);
        end
    endtask

    integer i;
    initial begin
        repeat (5) @(negedge clk);
        rst = 0;
        repeat (400) feed(16'd200);
        if (starts != 0 || !led[4]) $fatal(1, "Steady DC should remain idle");
        for (i = 0; i < 160; i = i + 1) begin
            // Sparse zero-crossings break a consecutive instantaneous-threshold detector.
            if (i % 20 == 0 || i % 20 == 10) feed(16'd200);
            else if (i % 20 < 10) feed(16'd4200);
            else feed(16'(-3800));
        end
        if (starts != 1) $fatal(1, "Voice did not trigger VAD");
        repeat (3100) feed(16'd200);
        if (ends != 0 || !led[0]) $fatal(1, "VAD hangover too short");
        repeat (350) feed(16'd200);
        wait (ends == 1);
        if (samples < 3456 || voice_samples != 144) $fatal(1, "VAD clipped pre-roll or hangover");
        @(negedge clk);
        abort_valid = 1;
        @(negedge clk);
        abort_valid = 0;
        repeat (300) feed(16'd200);
        if (starts != 1 || led != 5'b10000) $fatal(1, "VAD did not recover to idle");
        // Verify PTT warmup emits WARMUP_START (7) and early release cancels without REC_START.
        ptt_btn = 1;
        repeat (10) @(negedge clk);
        feed(16'd200);
        feed(16'd200);
        if (warmups != 1 || starts != 1 || !led[1]) $fatal(1, "PTT warmup did not start");
        ptt_btn = 0;
        repeat (10) @(negedge clk);
        if (starts != 1 || !led[4]) $fatal(1, "Early PTT release did not cancel warmup");
        // Verify holding PTT through full warmup (4 samples) transitions to RECORD.
        ptt_btn = 1;
        repeat (10) @(negedge clk);
        repeat (4) feed(16'd200);
        repeat (4) @(negedge clk);
        if (warmups != 2 || starts != 2 || !led[0]) $fatal(1, "Completed PTT warmup did not start recording");
        ptt_btn = 0;
        $display("tb_vad PASS");
        $finish;
    end
    initial #1000000 $fatal(1, "tb_vad watchdog");
endmodule
