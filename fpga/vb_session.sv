`timescale 1ns/1ps
module vb_session #(
    parameter integer DEBOUNCE_CLKS = 1000000,
    parameter integer RECORD_MAX_SAMPLES = 240000,
    parameter integer REPLY_TIMEOUT_SAMPLES = 960000,
    parameter integer PLAY_GAP_SAMPLES = 8000,
    parameter integer PTT_WARMUP_SAMPLES = 16000,
    parameter integer POST_PLAY_QUIET_SAMPLES = 6400
) (
    input  wire        clk, rst, ptt_btn, mode_auto, replay_btn,
    input  wire [15:0] mic_sample,
    input  wire        mic_valid, play_req,
    output wire [15:0] play_sample,
    input  wire        rx_valid, rx_bad, rx_saved, rx_ascii,
    input  wire [7:0]  rx_type, rx_turn,
    input  wire [15:0] rx_seq, rx_len,
    output wire        rx_hold,
    output wire [8:0]  rx_index,
    input  wire [7:0]  rx_data,
    output reg         tx_valid,
    input  wire        tx_ready,
    output reg  [7:0]  tx_type,
    output reg  [15:0] tx_seq,
    output reg  [9:0]  tx_len,
    output reg  [7:0]  turn,
    input  wire [8:0]  tx_index,
    output wire [7:0]  tx_data,
    input  wire        tx_take,
    output wire        text_write, text_commit,
    output wire [7:0]  text_index, text_byte, text_length,
    output wire [4:0]  led
);
    localparam [7:0] REC_START = 8'h01, REC_PCM = 8'h02, REC_END = 8'h03,
                     STATUS = 8'h04, ACK = 8'h05, PLAY_STARTED = 8'h06,
                     WARMUP_START = 8'h07, REPLAY_REQ = 8'h08,
                     LCD_TEXT = 8'h11, PLAY_PCM = 8'h12, PLAY_END = 8'h13,
                     ABORT = 8'h14, SET_MODE = 8'h15, PLAY_START = 8'h16;
    localparam [2:0] IDLE = 0, RECORD = 1, DRAIN = 2, REPLY = 3, CLEAN = 4, WARMUP = 5;
    localparam [2:0] NONE = 0, WAIT_ROOM = 1, COPY_PCM = 2, COPY_LCD = 3, COMMIT_LCD = 4;
    localparam integer DB_W = $clog2(DEBOUNCE_CLKS + 1);
    localparam integer REC_W = $clog2(RECORD_MAX_SAMPLES + 1);
    localparam integer WARM_W = $clog2(PTT_WARMUP_SAMPLES + 2);
    localparam integer COOL_W = $clog2(POST_PLAY_QUIET_SAMPLES + 2);
    localparam integer WAIT_MAX = REPLY_TIMEOUT_SAMPLES > PLAY_GAP_SAMPLES ?
                                REPLY_TIMEOUT_SAMPLES : PLAY_GAP_SAMPLES;
    localparam integer WAIT_W = $clog2(WAIT_MAX + 1);
    localparam [DB_W-1:0] DB_LAST = DB_W'(DEBOUNCE_CLKS - 1);
    localparam [REC_W-1:0] REC_LAST = REC_W'(RECORD_MAX_SAMPLES - 1);
    localparam [WARM_W-1:0] WARM_LAST = WARM_W'((PTT_WARMUP_SAMPLES > 0) ? (PTT_WARMUP_SAMPLES - 1) : 0);
    localparam [COOL_W-1:0] COOL_INIT = COOL_W'(POST_PLAY_QUIET_SAMPLES);
    localparam [WAIT_W-1:0] REPLY_LAST = WAIT_W'(REPLY_TIMEOUT_SAMPLES - 1);
    localparam [WAIT_W-1:0] GAP_LAST = WAIT_W'(PLAY_GAP_SAMPLES - 1);
    reg [2:0] state, commit_state;

    (* ASYNC_REG = "TRUE" *) reg [1:0] ptt_sync, auto_sync, replay_sync;
    reg [DB_W-1:0] debounce, replay_db;
    reg ptt, ptt_prev, replay_q, replay_prev;
    reg host_mode_en, host_auto_mode;
    wire automatic_mode = auto_sync[1];
    wire effective_auto = host_mode_en ? host_auto_mode : automatic_mode;
    wire ptt_start = ptt && !ptt_prev;
    wire replay_start = replay_q && !replay_prev;
    always @(posedge clk) begin
        if (rst) begin
            ptt_sync <= 0;
            auto_sync <= 0;
            replay_sync <= 0;
            ptt <= 0;
            ptt_prev <= 0;
            replay_q <= 0;
            replay_prev <= 0;
            debounce <= 0;
            replay_db <= 0;
        end else begin
            ptt_sync <= {ptt_sync[0], ptt_btn};
            auto_sync <= {auto_sync[0], mode_auto};
            replay_sync <= {replay_sync[0], replay_btn};
            ptt_prev <= ptt;
            replay_prev <= replay_q;
            if (ptt_sync[1] == ptt) debounce <= 0;
            else if (debounce == DB_LAST) begin
                ptt <= ptt_sync[1];
                debounce <= 0;
            end else debounce <= debounce + 1'b1;
            if (replay_sync[1] == replay_q) replay_db <= 0;
            else if (replay_db == DB_LAST) begin
                replay_q <= replay_sync[1];
                replay_db <= 0;
            end else replay_db <= replay_db + 1'b1;
        end
    end

    // Pipeline DC rejection and the smoothed envelope across the clocks between
    // mic samples. VAD consumes the previous envelope; transmitted PCM stays raw.
    reg [3:0] vad_pipe;
    reg signed [15:0] prev_mic;
    reg signed [17:0] delta, decay, dc;
    reg [17:0] magnitude, envelope;
    reg signed [18:0] env_delta;
    wire voice_on = envelope >= 18'd900;
    wire voice_hold = envelope >= 18'd500;
    reg vad_armed, rec_auto;
    reg [6:0] onset;
    reg [11:0] quiet;
    reg [COOL_W-1:0] vad_cooldown;
    wire vad_ready = (state == IDLE) && effective_auto && (vad_cooldown == 0);
    wire vad_start = mic_valid && vad_armed && voice_on && onset == 7'd95;
    always @(posedge clk) begin
        if (rst) begin
            vad_pipe <= 0;
            prev_mic <= 0;
            delta <= 0;
            decay <= 0;
            dc <= 0;
            magnitude <= 0;
            env_delta <= 0;
            envelope <= 0;
            vad_armed <= 0;
            onset <= 0;
            quiet <= 0;
        end else begin
            vad_pipe <= {vad_pipe[2:0], mic_valid};
            if (mic_valid) begin
                prev_mic <= mic_sample;
                delta <= $signed({{2{mic_sample[15]}}, mic_sample}) -
                         $signed({{2{prev_mic[15]}}, prev_mic});
                decay <= dc - (dc >>> 8);
            end
            if (vad_pipe[0]) dc <= delta + decay;
            if (vad_pipe[1]) magnitude <= dc[17] ? $unsigned(-dc) : $unsigned(dc);
            if (vad_pipe[2]) env_delta <= $signed({1'b0, magnitude}) - $signed({1'b0, envelope});
            if (vad_pipe[3]) envelope <= envelope + 18'(env_delta >>> 5);
            if (!vad_ready) begin
                vad_armed <= 0;
                onset <= 0;
            end else if (mic_valid) begin
                if (!voice_hold) vad_armed <= 1;
                if (voice_on && vad_armed && !vad_start) onset <= onset + 1'b1;
                else onset <= 0;
            end
            if (state != RECORD || !rec_auto) quiet <= 0;
            else if (mic_valid) begin
                if (voice_hold) quiet <= 0;
                else quiet <= quiet + 1'b1;
            end
        end
    end

    reg start_pending, ack_pending, started_pending, fault_pending, fault_latched;
    reg warmup_pending, replay_pending;
    reg [7:0] fault_code, tx_inflight;
    reg [15:0] rec_seq, play_seq, ack_seq;
    reg [REC_W-1:0] rec_count;
    reg [WARM_W-1:0] warmup_count;
    reg [WAIT_W-1:0] reply_age;
    reg play_seen, play_ended, playing;
    reg [9:0] commit_len;
    reg [8:0] commit_index;
    reg [7:0] sample_lo;
    wire [15:0] rec_head, play_head;
    wire [9:0] rec_level;
    wire [10:0] play_level;
    wire launch = tx_valid && tx_ready;
    wire owned = rx_turn == turn;
    wire host_abort = state != IDLE && state != CLEAN && owned && rx_valid &&
                      rx_type == ABORT && rx_seq == 0 && rx_len == 0;
    wire set_mode_frame = state == IDLE && rx_valid && rx_type == SET_MODE &&
                          rx_seq == 0 && rx_len == 1 && rx_saved;
    wire play_start_frame = state == IDLE && rx_valid && rx_type == PLAY_START &&
                            rx_seq == 0 && rx_len == 0;
    wire rec_idle = state == IDLE && effective_auto && vad_cooldown == 0;
    wire rec_push = mic_valid && (state == RECORD || rec_idle);
    wire rec_tx_pop = tx_take && tx_inflight == REC_PCM && tx_index[0];
    wire rec_overrun = state == RECORD && rec_push && rec_level[9] && !rec_tx_pop;
    wire [WAIT_W-1:0] wait_last = play_seen ? GAP_LAST : REPLY_LAST;
    wire reply_timeout = state == REPLY && !play_ended && commit_state == NONE &&
                         play_req && reply_age == wait_last;
    wire accept_play = state == REPLY && owned && rx_valid && !play_ended &&
                       !ack_pending && commit_state == NONE && rx_seq == play_seq;
    wire pcm_frame = accept_play && rx_type == PLAY_PCM && rx_saved &&
                     rx_len >= 2 && rx_len <= 512 && !rx_len[0];
    wire end_frame = accept_play && rx_type == PLAY_END && rx_len == 0;
    wire lcd_frame = state == REPLY && owned && rx_valid && rx_type == LCD_TEXT &&
                     rx_seq == 0 && rx_len >= 1 && rx_len <= 192 && rx_ascii &&
                     rx_saved && commit_state == NONE && !play_ended;
    wire bad_reply = state == REPLY && owned && (rx_bad ||
                     (rx_valid && !host_abort && !pcm_frame && !end_frame && !lcd_frame));
    wire fault = rec_overrun || bad_reply || (reply_timeout && !pcm_frame && !end_frame);
    wire stop_turn = fault || host_abort;

    // Leave an in-flight outbound PCM frame intact even if the turn aborts.
    vb_fifo #(.ADDR_W(9)) rec_fifo (
        .clk(clk), .rst(rst || state == REPLY || state == WARMUP ||
                        (state == CLEAN && tx_ready) ||
                        (state == IDLE && !rec_idle)),
        .push(rec_push), .pop(rec_tx_pop || (rec_idle && mic_valid && rec_level >= 256)),
        .data_in(mic_sample), .data_out(rec_head), .level(rec_level)
    );
    assign tx_data = tx_inflight == STATUS ? fault_code :
                     tx_index[0] ? rec_head[15:8] : rec_head[7:0];

    wire play_available = state == REPLY && !stop_turn && play_level != 0 &&
                          (playing || play_level >= 512 || play_ended);
    wire play_pop = play_req && play_available;
    assign play_sample = play_available ? play_head : 16'b0;
    vb_fifo #(.ADDR_W(10)) play_fifo (
        .clk(clk), .rst(rst || state != REPLY || stop_turn),
        .push(commit_state == COPY_PCM && commit_index[0]), .pop(play_pop),
        .data_in({rx_data, sample_lo}), .data_out(play_head), .level(play_level)
    );

    assign rx_hold = commit_state != NONE;
    assign rx_index = commit_index;
    assign text_index = commit_index[7:0];
    assign text_byte = rx_data;
    assign text_length = commit_len[7:0];
    assign text_write = commit_state == COPY_LCD && !stop_turn;
    assign text_commit = commit_state == COMMIT_LCD && !stop_turn;
    assign led = {state == IDLE, fault_latched, playing,
                  (state == REPLY && !playing) || state == WARMUP,
                  state == RECORD || state == DRAIN};

    always @* begin
        tx_valid = 0;
        tx_type = 0;
        tx_seq = 0;
        tx_len = 0;
        if (state == CLEAN && fault_pending) begin
            tx_valid = 1;
            tx_type = STATUS;
            tx_len = 1;
        end else if (!stop_turn) begin
            if (warmup_pending) begin
                tx_valid = 1;
                tx_type = WARMUP_START;
            end else if (replay_pending && state == IDLE) begin
                tx_valid = 1;
                tx_type = REPLAY_REQ;
            end else if (start_pending) begin
                tx_valid = 1;
                tx_type = REC_START;
            end else if (state == RECORD || state == DRAIN) begin
                if (rec_level >= 256 || (state == DRAIN && rec_level != 0)) begin
                    tx_valid = 1;
                    tx_type = REC_PCM;
                    tx_seq = rec_seq;
                    tx_len = rec_level >= 256 ? 10'd512 : {rec_level[8:0], 1'b0};
                end else if (state == DRAIN) begin
                    tx_valid = 1;
                    tx_type = REC_END;
                    tx_seq = rec_seq;
                end
            end else if (ack_pending) begin
                tx_valid = 1;
                tx_type = ACK;
                tx_seq = ack_seq;
            end else if (started_pending) begin
                tx_valid = 1;
                tx_type = PLAY_STARTED;
            end
        end
    end

    always @(posedge clk) begin
        if (rst) begin
            state <= IDLE;
            turn <= 0;
            rec_auto <= 0;
            host_mode_en <= 0;
            host_auto_mode <= 0;
            rec_seq <= 1;
            play_seq <= 1;
            ack_seq <= 0;
            rec_count <= 0;
            warmup_count <= 0;
            vad_cooldown <= 0;
            reply_age <= 0;
            start_pending <= 0;
            warmup_pending <= 0;
            replay_pending <= 0;
            ack_pending <= 0;
            started_pending <= 0;
            fault_pending <= 0;
            fault_latched <= 0;
            fault_code <= 0;
            tx_inflight <= 0;
            play_seen <= 0;
            play_ended <= 0;
            playing <= 0;
            commit_state <= NONE;
            commit_len <= 0;
            commit_index <= 0;
            sample_lo <= 0;
        end else if (stop_turn) begin
            state <= CLEAN;
            start_pending <= 0;
            warmup_pending <= 0;
            replay_pending <= 0;
            ack_pending <= 0;
            started_pending <= 0;
            playing <= 0;
            commit_state <= NONE;
            commit_index <= 0;
            fault_pending <= fault;
            if (fault) begin
                fault_latched <= 1;
                fault_code <= rec_overrun ? 8'd1 : bad_reply ? 8'd2 : 8'd3;
            end
        end else begin
            if (mic_valid && vad_cooldown != 0) vad_cooldown <= vad_cooldown - 1'b1;
            if (launch) begin
                tx_inflight <= tx_type;
                case (tx_type)
                    WARMUP_START: warmup_pending <= 0;
                    REPLAY_REQ: replay_pending <= 0;
                    REC_START: start_pending <= 0;
                    REC_PCM: rec_seq <= rec_seq + 1'b1;
                    ACK: ack_pending <= 0;
                    PLAY_STARTED: started_pending <= 0;
                    STATUS: fault_pending <= 0;
                    default: ;
                endcase
            end
            case (state)
                IDLE: begin
                    commit_index <= 0;
                    if (set_mode_frame) begin
                        host_mode_en <= rx_data[1];
                        host_auto_mode <= rx_data[0];
                    end else if (play_start_frame) begin
                        turn <= rx_turn;
                        state <= REPLY;
                        play_seq <= 1;
                        play_seen <= 0;
                        play_ended <= 0;
                        reply_age <= 0;
                        ack_seq <= 0;
                        ack_pending <= 1;
                        replay_pending <= 0;
                        fault_latched <= 0;
                    end else if (ptt_start) begin
                        turn <= turn + 1'b1;
                        rec_auto <= 0;
                        rec_count <= 0;
                        rec_seq <= 1;
                        warmup_count <= 0;
                        replay_pending <= 0;
                        fault_latched <= 0;
                        if (PTT_WARMUP_SAMPLES == 0) begin
                            start_pending <= 1;
                            state <= RECORD;
                        end else begin
                            warmup_pending <= 1;
                            state <= WARMUP;
                        end
                    end else if (effective_auto && vad_start) begin
                        turn <= turn + 1'b1;
                        start_pending <= 1;
                        state <= RECORD;
                        rec_auto <= 1;
                        rec_count <= 0;
                        rec_seq <= 1;
                        replay_pending <= 0;
                        fault_latched <= 0;
                    end else if (replay_start && !replay_pending) begin
                        replay_pending <= 1;
                    end
                end
                WARMUP: begin
                    if (!ptt) begin
                        warmup_pending <= 0;
                        state <= IDLE;
                    end else if (mic_valid) begin
                        if (warmup_count == WARM_LAST) begin
                            warmup_pending <= 0;
                            start_pending <= 1;
                            rec_count <= 0;
                            rec_seq <= 1;
                            state <= RECORD;
                        end else begin
                            warmup_count <= warmup_count + 1'b1;
                        end
                    end
                end
                RECORD: begin
                    if (mic_valid) rec_count <= rec_count + 1'b1;
                    if ((!rec_auto && !ptt) || (rec_auto && !effective_auto) ||
                        (mic_valid && (rec_count == REC_LAST ||
                                      (rec_auto && !voice_hold && quiet == 12'd3199))))
                        state <= DRAIN;
                end
                DRAIN: if (launch && tx_type == REC_END) begin
                    state <= REPLY;
                    play_seq <= 1;
                    play_seen <= 0;
                    play_ended <= 0;
                    reply_age <= 0;
                end
                REPLY: begin
                    if (play_req && !play_ended && commit_state == NONE)
                        reply_age <= reply_age + 1'b1;
                    if (play_pop && !playing) begin
                        playing <= 1;
                        started_pending <= 1;
                    end
                    if (pcm_frame || lcd_frame) begin
                        commit_len <= rx_len[9:0];
                        commit_index <= 0;
                        commit_state <= pcm_frame ? WAIT_ROOM : COPY_LCD;
                        if (pcm_frame) begin
                            play_seen <= 1;
                            reply_age <= 0;
                        end
                    end else if (end_frame) begin
                        play_ended <= 1;
                        ack_seq <= play_seq;
                        ack_pending <= 1;
                    end else case (commit_state)
                        WAIT_ROOM: if (play_level <= 11'd1024 - {2'b0, commit_len[9:1]})
                            commit_state <= COPY_PCM;
                        COPY_PCM: begin
                            if (!commit_index[0]) sample_lo <= rx_data;
                            if ({1'b0, commit_index} == commit_len - 10'd1) begin
                                commit_state <= NONE;
                                commit_index <= 0;
                                ack_seq <= play_seq;
                                ack_pending <= 1;
                                play_seq <= play_seq + 1'b1;
                            end else commit_index <= commit_index + 1'b1;
                        end
                        COPY_LCD: begin
                            if ({1'b0, commit_index} == commit_len - 10'd1)
                                commit_state <= COMMIT_LCD;
                            else commit_index <= commit_index + 1'b1;
                        end
                        COMMIT_LCD: begin
                            commit_state <= NONE;
                            commit_index <= 0;
                        end
                        default: ;
                    endcase
                    if (play_ended && play_level == 0 && !ack_pending && !started_pending && tx_ready) begin
                        state <= IDLE;
                        playing <= 0;
                        vad_cooldown <= COOL_INIT;
                    end
                end
                CLEAN: if (tx_ready && !fault_pending) begin
                    state <= IDLE;
                    vad_cooldown <= COOL_INIT;
                end
                default: state <= IDLE;
            endcase
        end
    end
endmodule
