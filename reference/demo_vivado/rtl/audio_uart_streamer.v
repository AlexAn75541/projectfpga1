// ============================================================================
// audio_uart_streamer.v
// Gui mau mic len laptop qua UART, xen ke byte credit cua bo phat.
//
// Dinh dang FPGA -> laptop (tu dong bo):
//   Goi mau mic (3 byte): [1 s23..s17] [0 s16..s10] [0 s9..s3]
//   Byte credit 0x4B ('K'): chi chen GIUA hai goi, khong bao gio nam trong goi.
// => Laptop: byte co bit 7 = 0 xuat hien khi dang cho dau goi = credit.
//
// Bang thong (2 Mbaud): moi mau cach nhau 2048 clk; 1 goi = 1500 clk,
// 1 credit = 500 clk -> du cho ca hai, khong can FIFO.
// ============================================================================
module audio_uart_streamer #(
    parameter CLKS_PER_BIT = 50          // 100 MHz / 2 Mbaud
)(
    input  wire        clk,
    input  wire        rst,
    input  wire [23:0] sample,           // mau mic 24 bit bu 2
    input  wire        sample_valid,     // xung 1 chu ky khi co mau moi
    input  wire        credit_req,       // xung: can gui 1 byte credit
    output wire        uart_txd,         // -> RsTx
    output reg         overflow          // = 1 (giu) neu tung mat mau mic
);

    localparam [7:0] CREDIT_BYTE = 8'h4B;

    reg  [23:0] hold;
    reg  [1:0]  idx;
    reg         sending;
    reg         tx_start;
    reg  [7:0]  tx_byte;
    reg  [7:0]  credit_pending;
    wire        tx_busy;

    uart_tx #(.CLKS_PER_BIT(CLKS_PER_BIT)) u_tx (
        .clk  (clk),
        .rst  (rst),
        .data (tx_byte),
        .start(tx_start),
        .tx   (uart_txd),
        .busy (tx_busy)
    );

    wire can_issue   = ~tx_busy & ~tx_start;
    wire send_sample = can_issue &  sending;
    wire send_credit = can_issue & ~sending & (credit_pending != 8'd0);

    always @(posedge clk) begin
        if (rst) begin
            hold           <= 24'd0;
            idx            <= 2'd0;
            sending        <= 1'b0;
            tx_start       <= 1'b0;
            tx_byte        <= 8'hFF;
            overflow       <= 1'b0;
            credit_pending <= 8'd0;
        end else begin
            tx_start <= 1'b0;

            // nhan mau mic moi
            if (sample_valid) begin
                if (sending)
                    overflow <= 1'b1;
                else begin
                    hold    <= sample;
                    idx     <= 2'd0;
                    sending <= 1'b1;
                end
            end

            // gui byte cua goi mau (uu tien) ...
            if (send_sample) begin
                case (idx)
                    2'd0:    tx_byte <= {1'b1, hold[23:17]};
                    2'd1:    tx_byte <= {1'b0, hold[16:10]};
                    default: tx_byte <= {1'b0, hold[9:3]};
                endcase
                tx_start <= 1'b1;
                if (idx == 2'd2) sending <= 1'b0;
                else             idx     <= idx + 2'd1;
            end
            // ... hoac byte credit khi dang ranh giua cac goi
            else if (send_credit) begin
                tx_byte  <= CREDIT_BYTE;
                tx_start <= 1'b1;
            end

            case ({credit_req, send_credit})
                2'b10: credit_pending <= credit_pending + 8'd1;
                2'b01: credit_pending <= credit_pending - 8'd1;
                default: ;
            endcase
        end
    end

endmodule
