`timescale 1ns/1ps
module top #(
    parameter integer LCD_ENABLE = 1,
    parameter integer DEBOUNCE_CLKS = 1000000,
    parameter integer RECORD_MAX_SAMPLES = 240000,
    parameter integer REPLY_TIMEOUT_SAMPLES = 960000,
    parameter integer PLAY_GAP_SAMPLES = 8000
) (
    input  wire       clk, rst_btn, ptt_btn, mode_auto, mic_sd, uart_rxd,
    output wire       mic_sck, mic_ws, mic_lr,
    output wire       amp_bclk, amp_lrc, amp_din, amp_sd,
    output wire       uart_txd,
    output wire [4:0] led,
    inout  wire       lcd_scl, lcd_sda
);
    (* ASYNC_REG = "TRUE" *) reg [1:0] rst_sync = 2'b11;
    always @(posedge clk) rst_sync <= {rst_sync[0], rst_btn};
    wire rst = rst_sync[1];

    wire [15:0] mic_sample, play_sample;
    wire mic_valid, play_req;
    vb_audio audio (
        .clk(clk), .rst(rst), .mic_sd(mic_sd), .bclk(mic_sck), .ws(mic_ws),
        .din(amp_din), .mic_sample(mic_sample), .mic_valid(mic_valid),
        .play_req(play_req), .play_sample(play_sample)
    );
    assign mic_lr = 1'b0;
    assign amp_bclk = mic_sck;
    assign amp_lrc = mic_ws;
    assign amp_sd = !rst;

    wire [7:0] uart_rx_data, uart_tx_data;
    wire uart_rx_valid, uart_rx_error, uart_tx_valid, uart_tx_ready;
    vb_uart_rx uart_rx (clk, rst, uart_rxd, uart_rx_data, uart_rx_valid, uart_rx_error);
    vb_uart_tx uart_tx (clk, rst, uart_tx_data, uart_tx_valid, uart_tx_ready, uart_txd);

    wire rx_hold, rx_valid, rx_bad, rx_saved, rx_ascii;
    wire [8:0] rx_index, tx_index;
    wire [7:0] rx_type, rx_turn, rx_data, tx_type, tx_turn, tx_data;
    wire [15:0] rx_seq, rx_len, tx_seq;
    wire [9:0] tx_len;
    wire tx_valid, tx_ready, tx_take;
    vb_frame_rx frame_rx (
        .clk(clk), .rst(rst), .data(uart_rx_data), .byte_valid(uart_rx_valid),
        .byte_error(uart_rx_error), .hold_payload(rx_hold), .read_index(rx_index),
        .read_data(rx_data), .frame_valid(rx_valid), .bad_frame(rx_bad),
        .payload_saved(rx_saved), .ascii_only(rx_ascii), .frame_type(rx_type),
        .frame_turn(rx_turn), .frame_seq(rx_seq), .frame_len(rx_len)
    );
    vb_frame_tx frame_tx (
        .clk(clk), .rst(rst), .frame_valid(tx_valid), .frame_ready(tx_ready),
        .frame_type(tx_type), .frame_turn(tx_turn), .frame_seq(tx_seq), .frame_len(tx_len),
        .payload_index(tx_index), .payload_data(tx_data), .payload_take(tx_take),
        .data(uart_tx_data), .byte_valid(uart_tx_valid), .byte_ready(uart_tx_ready)
    );

    wire text_write, text_commit, lcd_error;
    wire [7:0] text_index, text_byte, text_length;
    wire [4:0] status_led;
    vb_session #(
        .DEBOUNCE_CLKS(DEBOUNCE_CLKS), .RECORD_MAX_SAMPLES(RECORD_MAX_SAMPLES),
        .REPLY_TIMEOUT_SAMPLES(REPLY_TIMEOUT_SAMPLES), .PLAY_GAP_SAMPLES(PLAY_GAP_SAMPLES)
    ) session (
        .clk(clk), .rst(rst), .ptt_btn(ptt_btn), .mode_auto(mode_auto),
        .mic_sample(mic_sample), .mic_valid(mic_valid), .play_req(play_req), .play_sample(play_sample),
        .rx_valid(rx_valid), .rx_bad(rx_bad), .rx_saved(rx_saved), .rx_ascii(rx_ascii),
        .rx_type(rx_type), .rx_turn(rx_turn), .rx_seq(rx_seq), .rx_len(rx_len),
        .rx_hold(rx_hold), .rx_index(rx_index), .rx_data(rx_data),
        .tx_valid(tx_valid), .tx_ready(tx_ready), .tx_type(tx_type), .tx_seq(tx_seq),
        .tx_len(tx_len), .turn(tx_turn), .tx_index(tx_index), .tx_data(tx_data), .tx_take(tx_take),
        .text_write(text_write), .text_commit(text_commit), .text_index(text_index),
        .text_byte(text_byte), .text_length(text_length), .led(status_led)
    );
    // LED 0 recording/draining, 1 processing, 2 playing, 3 fault, 4 idle.
    assign led = {status_led[4], status_led[3] || lcd_error, status_led[2:0]};

    generate
        if (LCD_ENABLE) begin : with_lcd
            i2c_lcd #(.CLK_HZ(100000000)) lcd (
                .clk(clk), .rst(rst), .text_commit(text_commit), .text_write(text_write),
                .text_index(text_index), .text_byte(text_byte), .text_length(text_length),
                .scl(lcd_scl), .sda(lcd_sda), .error(lcd_error)
            );
        end else begin : without_lcd
            assign lcd_scl = 1'bz;
            assign lcd_sda = 1'bz;
            assign lcd_error = 1'b0;
        end
    endgenerate
endmodule
