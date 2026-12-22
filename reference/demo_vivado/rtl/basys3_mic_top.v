// ============================================================================
// basys3_mic_top.v
// Top module cho Basys 3: GHI AM va PHAT dong thoi (full duplex).
//
//   - INMP441 -> I2S -> FPGA -> UART (RsTx) -> laptop       (ghi am, chay lien tuc)
//   - laptop -> UART (RsRx) -> FIFO -> I2S -> MAX98357A     (phat khi laptop gui)
//   Mic va ampli dung chung SCK/WS. Byte credit cua bo phat duoc chen
//   giua cac goi mau mic tren duong RsTx.
//   Dung script song_cong.py (ca hai), ghi_am_mp3.py (chi ghi)
//   hoac phat_mp3.py (chi phat) tren laptop.
//
//   btnC : reset
//   sw0  : chon kenh mic. 0 -> trai (L/R = GND), 1 -> phai (L/R = VDD).
//   LED0..LED6  : muc am mic (moi LED ~ 12 dB)
//   LED7        : sang neu tung mat mau mic khi gui len laptop
//   LED8..LED14 : muc am dang phat ra loa (moi LED ~ 12 dB)
//   LED15       : sang khi FIFO phat rong (chua co / het du lieu)
// ============================================================================
module basys3_mic_top (
    input  wire        clk,       // 100 MHz, chan W5
    input  wire        btnC,      // reset
    input  wire        sw0,       // chon kenh mic

    // INMP441 - Pmod JA hang tren
    output wire        mic_sck,   // JA1
    output wire        mic_ws,    // JA2
    input  wire        mic_sd,    // JA3
    output wire        mic_lr,    // JA4

    // MAX98357A - Pmod JA hang duoi
    output wire        amp_bclk,  // JA7
    output wire        amp_lrc,   // JA8
    output wire        amp_din,   // JA9
    output wire        amp_sd,    // JA10 (1 = bat ampli)

    // USB-UART
    output wire        RsTx,      // FPGA -> laptop (A18)
    input  wire        RsRx,      // laptop -> FPGA (B18)

    output wire [15:0] led
);

    // ---- dong bo nut reset va cong tac ----
    reg [1:0] rst_sync = 2'b11;
    reg [1:0] sw0_sync = 2'b00;
    always @(posedge clk) begin
        rst_sync <= {rst_sync[0], btnC};
        sw0_sync <= {sw0_sync[0], sw0};
    end
    wire rst = rst_sync[1];
    wire sel = sw0_sync[1];

    assign mic_lr = sel;
    assign amp_sd = ~rst;                // ampli bat, tat khi dang reset

    // ---- I2S master dung chung cho mic va ampli ----
    wire               i2s_sck, i2s_ws, i2s_dout;
    wire signed [23:0] left_data, right_data;
    wire               left_valid, right_valid;
    wire [23:0]        play_sample;
    wire               play_valid;
    wire               tx_req;

    i2s_master #(
        .CLK_DIV_HALF(16)                // SCK = 3.125 MHz, Fs = 48.828 kHz
    ) u_i2s (
        .clk        (clk),
        .rst        (rst),
        .i2s_sck    (i2s_sck),
        .i2s_ws     (i2s_ws),
        .i2s_sd     (mic_sd),
        .i2s_dout   (i2s_dout),
        .left_data  (left_data),
        .left_valid (left_valid),
        .right_data (right_data),
        .right_valid(right_valid),
        .tx_left    (play_sample),       // phat cung mau ra ca 2 kenh
        .tx_right   (play_sample),
        .tx_req     (tx_req)
    );

    assign mic_sck  = i2s_sck;
    assign mic_ws   = i2s_ws;
    assign amp_bclk = i2s_sck;
    assign amp_lrc  = i2s_ws;
    assign amp_din  = i2s_dout;

    // ---- huong PHAT: laptop -> FIFO -> ampli ----
    wire credit;
    wire fifo_empty;
    wire play_overflow;

    audio_player #(
        .CLKS_PER_BIT(50),               // 100 MHz / 2 Mbaud
        .ADDR_W      (13),               // FIFO 8192 mau
        .CREDIT_SHIFT(8)                 // 1 credit = 256 mau
    ) u_player (
        .clk        (clk),
        .rst        (rst),
        .enable     (1'b1),
        .uart_rxd   (RsRx),
        .credit     (credit),
        .play_req   (tx_req),
        .play_sample(play_sample),
        .play_valid (play_valid),
        .fifo_empty (fifo_empty),
        .overflow   (play_overflow)
    );

    // ---- huong GHI: mic -> laptop, kem byte credit ----
    wire signed [23:0] mic_sample = sel ? right_data  : left_data;
    wire               mic_valid  = sel ? right_valid : left_valid;
    wire               mic_overflow;

    audio_uart_streamer #(
        .CLKS_PER_BIT(50)
    ) u_stream (
        .clk         (clk),
        .rst         (rst),
        .sample      (mic_sample),
        .sample_valid(mic_valid),
        .credit_req  (credit),
        .uart_txd    (RsTx),
        .overflow    (mic_overflow)
    );

    // ---- LED ----
    vu_meter #(.N_LED(7), .FIRST_BIT(8), .STEP(2)) u_vu_mic (
        .clk(clk), .rst(rst),
        .sample(mic_sample), .valid(mic_valid),
        .bar(led[6:0])
    );

    vu_meter #(.N_LED(7), .FIRST_BIT(8), .STEP(2)) u_vu_play (
        .clk(clk), .rst(rst),
        .sample(play_sample), .valid(play_valid),
        .bar(led[14:8])
    );

    assign led[7]  = mic_overflow;
    assign led[15] = fifo_empty;

endmodule
