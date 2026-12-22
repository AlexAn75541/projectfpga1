// ============================================================================
// i2s_master.v  (thay cho i2s_inmp441_rx.v)
// I2S master: tao SCK/WS, nhan du lieu tu INMP441 (chan SD) va dong thoi
// phat du lieu ra MAX98357A (chan DIN). Mic va ampli dung chung SCK/WS.
//
// Mac dinh voi clk = 100 MHz va CLK_DIV_HALF = 16:
//   SCK = 3.125 MHz, Fs = SCK / 64 = 48.828 kHz
//
// Khung I2S: 64 nhip SCK = 2 kenh x 32 bit. WS = 0 -> trai, WS = 1 -> phai.
// MSB tre 1 nhip sau khi WS doi. Du lieu doi o suon xuong SCK,
// lay mau o suon len SCK.
//   - Nhan: 24 bit o khe 1..24 cua moi kenh.
//   - Phat: 24 bit o khe 1..24, cac khe con lai = 0.
// ============================================================================
module i2s_master #(
    parameter CLK_DIV_HALF = 16
)(
    input  wire               clk,
    input  wire               rst,

    output reg                i2s_sck,     // -> SCK mic, BCLK ampli
    output reg                i2s_ws,      // -> WS mic,  LRC ampli
    input  wire               i2s_sd,      // <- SD mic
    output reg                i2s_dout,    // -> DIN ampli

    // ---- huong nhan (mic) ----
    output reg signed [23:0]  left_data,
    output reg                left_valid,
    output reg signed [23:0]  right_data,
    output reg                right_valid,

    // ---- huong phat (ampli) ----
    input  wire [23:0]        tx_left,     // mau se phat o khung ke tiep
    input  wire [23:0]        tx_right,
    output reg                tx_req       // xung 1 chu ky o dau moi khung:
                                           // tx_left/right vua duoc chot,
                                           // hay chuan bi mau tiep theo
);

    localparam DW = (CLK_DIV_HALF > 1) ? $clog2(CLK_DIV_HALF) : 1;

    reg [DW-1:0] div_cnt;
    reg [5:0]    bit_cnt;
    reg [1:0]    sd_sync;
    reg [23:0]   shift;        // thanh ghi dich nhan
    reg [23:0]   tx_shift;     // thanh ghi dich phat
    reg [23:0]   tx_hold_r;    // giu mau kenh phai cho nua khung sau

    wire       tick     = (div_cnt == CLK_DIV_HALF - 1);
    wire       sck_rise = tick & ~i2s_sck;
    wire       sck_fall = tick &  i2s_sck;
    wire [5:0] bit_next = bit_cnt + 6'd1;

    wire [4:0] slot      = bit_cnt[4:0];
    wire       channel   = bit_cnt[5];
    wire [4:0] slot_next = bit_next[4:0];

    always @(posedge clk) begin
        if (rst) begin
            div_cnt     <= 0;
            bit_cnt     <= 6'd0;
            i2s_sck     <= 1'b0;
            i2s_ws      <= 1'b0;
            i2s_dout    <= 1'b0;
            sd_sync     <= 2'b00;
            shift       <= 24'd0;
            tx_shift    <= 24'd0;
            tx_hold_r   <= 24'd0;
            left_data   <= 24'sd0;
            right_data  <= 24'sd0;
            left_valid  <= 1'b0;
            right_valid <= 1'b0;
            tx_req      <= 1'b0;
        end else begin
            left_valid  <= 1'b0;
            right_valid <= 1'b0;
            tx_req      <= 1'b0;

            sd_sync <= {sd_sync[0], i2s_sd};

            // ---- tao SCK ----
            if (tick) begin
                div_cnt <= 0;
                i2s_sck <= ~i2s_sck;
            end else begin
                div_cnt <= div_cnt + 1'b1;
            end

            // ---- suon xuong: sang nhip moi, cap nhat WS va DOUT ----
            if (sck_fall) begin
                bit_cnt <= bit_next;
                i2s_ws  <= bit_next[5];

                if (bit_next == 6'd0) begin          // dau khung, kenh trai
                    tx_shift  <= tx_left;
                    tx_hold_r <= tx_right;
                    tx_req    <= 1'b1;
                    i2s_dout  <= 1'b0;
                end else if (bit_next == 6'd32) begin // dau kenh phai
                    tx_shift  <= tx_hold_r;
                    i2s_dout  <= 1'b0;
                end else if (slot_next >= 5'd1 && slot_next <= 5'd24) begin
                    i2s_dout  <= tx_shift[23];         // MSB truoc
                    tx_shift  <= {tx_shift[22:0], 1'b0};
                end else begin
                    i2s_dout  <= 1'b0;
                end
            end

            // ---- suon len: lay mau SD tu mic ----
            if (sck_rise && slot >= 5'd1 && slot <= 5'd24) begin
                shift <= {shift[22:0], sd_sync[1]};
                if (slot == 5'd24) begin
                    if (channel == 1'b0) begin
                        left_data  <= {shift[22:0], sd_sync[1]};
                        left_valid <= 1'b1;
                    end else begin
                        right_data  <= {shift[22:0], sd_sync[1]};
                        right_valid <= 1'b1;
                    end
                end
            end
        end
    end

endmodule
