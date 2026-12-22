// ============================================================================
// audio_player.v
// Nhan mau am thanh tu laptop qua UART, dem vao FIFO (BRAM), va tra ra
// tung mau moi khi I2S can (play_req). Bao lai cho laptop bang "credit".
//
// Dinh dang laptop -> FPGA (giong chieu ghi am, tu dong bo):
//   byte 0 = 1 s[23:17], byte 1 = 0 s[16:10], byte 2 = 0 s[9:3]
//   Byte 0x7F dung rieng (khong nam trong mau) = lenh xoa FIFO.
//
// Dieu khien luong (FPGA -> laptop):
//   Moi khi phat xong 2^CREDIT_SHIFT mau (mac dinh 256), module phat 1 xung
//   'credit'. audio_uart_streamer se gui byte 0x4B len laptop, xen giua cac
//   goi mau mic. Laptop chi gui them dung so mau da duoc bao trong,
//   nen FIFO khong bao gio tran, du clock laptop va FPGA lech nhau.
// ============================================================================
module audio_player #(
    parameter CLKS_PER_BIT = 50,   // 100 MHz / 2 Mbaud
    parameter ADDR_W       = 13,   // FIFO 8192 mau (~168 ms)
    parameter CREDIT_SHIFT = 8     // 1 credit = 256 mau
)(
    input  wire        clk,
    input  wire        rst,
    input  wire        enable,        // 1 = hoat dong; 0 = xoa FIFO, im lang

    input  wire        uart_rxd,      // <- RsRx
    output wire        credit,        // xung: vua phat xong 1 khoi 256 mau

    input  wire        play_req,      // xung tu i2s_master (tx_req)
    output reg  [23:0] play_sample,   // mau dua sang i2s_master
    output reg         play_valid,    // xung khi play_sample vua cap nhat
    output wire        fifo_empty,
    output reg         overflow       // = 1 neu FIFO tung bi tran (khong nen xay ra)
);

    localparam DEPTH = 1 << ADDR_W;
    localparam [7:0] FLUSH_BYTE  = 8'h7F;

    // ------------------------------------------------------------------
    // UART RX + giai ma goi 3 byte
    // ------------------------------------------------------------------
    wire [7:0] rx_data;
    wire       rx_valid;

    uart_rx #(.CLKS_PER_BIT(CLKS_PER_BIT)) u_rx (
        .clk(clk), .rst(rst), .rxd(uart_rxd),
        .data(rx_data), .valid(rx_valid)
    );

    reg  [1:0]  pst;          // 0: cho byte dau, 1: cho byte 2, 2: cho byte 3
    reg  [6:0]  b0, b1;
    reg  [23:0] wr_data;
    reg         wr_en;
    reg         flush;

    always @(posedge clk) begin
        if (rst) begin
            pst <= 2'd0; b0 <= 7'd0; b1 <= 7'd0;
            wr_data <= 24'd0; wr_en <= 1'b0; flush <= 1'b0;
        end else begin
            wr_en <= 1'b0;
            flush <= 1'b0;
            if (rx_valid) begin
                if (rx_data[7]) begin
                    b0  <= rx_data[6:0];
                    pst <= 2'd1;
                end else begin
                    case (pst)
                        2'd1: begin b1 <= rx_data[6:0]; pst <= 2'd2; end
                        2'd2: begin
                            wr_data <= {b0, b1, rx_data[6:0], 3'b000};
                            wr_en   <= 1'b1;
                            pst     <= 2'd0;
                        end
                        default: if (rx_data == FLUSH_BYTE) flush <= 1'b1;
                    endcase
                end
            end
        end
    end

    // ------------------------------------------------------------------
    // FIFO dong bo (Vivado suy ra Block RAM)
    // ------------------------------------------------------------------
    reg [23:0]     mem [0:DEPTH-1];
    reg [ADDR_W-1:0] wptr, rptr;
    reg [ADDR_W:0]   count;
    reg [23:0]     rd_q;
    reg            rd_pending;

    wire clear   = rst | flush | ~enable;
    wire full    = (count == DEPTH);
    assign fifo_empty = (count == 0);

    wire do_wr = wr_en & ~full & enable;
    wire do_rd = play_req & ~fifo_empty & enable;

    always @(posedge clk) begin
        if (do_wr) mem[wptr] <= wr_data;
        rd_q <= mem[rptr];
    end

    always @(posedge clk) begin
        if (clear) begin
            wptr <= 0; rptr <= 0; count <= 0;
            rd_pending <= 1'b0;
            play_sample <= 24'd0;
            play_valid  <= 1'b0;
            if (rst) overflow <= 1'b0;
        end else begin
            play_valid <= 1'b0;
            if (wr_en & full & enable) overflow <= 1'b1;

            if (do_wr) wptr <= wptr + 1'b1;
            if (do_rd) rptr <= rptr + 1'b1;
            case ({do_wr, do_rd})
                2'b10: count <= count + 1'b1;
                2'b01: count <= count - 1'b1;
                default: ;
            endcase

            // rd_q chot mem[rptr] cung luc voi do_rd, dung no o chu ky sau
            rd_pending <= do_rd;
            if (rd_pending) begin
                play_sample <= rd_q;
                play_valid  <= 1'b1;
            end else if (play_req & fifo_empty) begin
                play_sample <= 24'd0;          // het du lieu -> im lang
                play_valid  <= 1'b1;
            end
        end
    end

    // ------------------------------------------------------------------
    // Credit: cu 2^CREDIT_SHIFT mau da phat thi phat 1 xung
    // ------------------------------------------------------------------
    reg [CREDIT_SHIFT-1:0] rd_cnt;

    assign credit = do_rd & (&rd_cnt);

    always @(posedge clk) begin
        if (clear) rd_cnt <= 0;
        else if (do_rd) rd_cnt <= rd_cnt + 1'b1;
    end

endmodule
