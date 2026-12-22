// ============================================================================
// uart_tx.v - Bo phat UART 8N1 don gian
// CLKS_PER_BIT = f_clk / baud. Mac dinh 100 MHz / 2 Mbaud = 50.
// ============================================================================
module uart_tx #(
    parameter CLKS_PER_BIT = 50
)(
    input  wire       clk,
    input  wire       rst,
    input  wire [7:0] data,    // byte can gui
    input  wire       start,   // xung 1 chu ky: bat dau gui 'data'
    output reg        tx,      // -> chan RsTx (muc nghi = 1)
    output wire       busy     // 1 khi dang gui
);

    localparam CW = (CLKS_PER_BIT > 1) ? $clog2(CLKS_PER_BIT) : 1;

    reg [CW-1:0] cnt;
    reg [3:0]    nbits;    // so bit da gui xong trong khung hien tai
    reg [8:0]    shreg;    // {stop, data[7:0]}
    reg          active;

    assign busy = active;

    always @(posedge clk) begin
        if (rst) begin
            tx     <= 1'b1;
            active <= 1'b0;
            cnt    <= 0;
            nbits  <= 4'd0;
            shreg  <= 9'h1FF;
        end else if (!active) begin
            tx <= 1'b1;
            if (start) begin
                shreg  <= {1'b1, data};
                tx     <= 1'b0;            // start bit
                cnt    <= 0;
                nbits  <= 4'd0;
                active <= 1'b1;
            end
        end else begin
            if (cnt == CLKS_PER_BIT - 1) begin
                cnt   <= 0;
                nbits <= nbits + 4'd1;
                if (nbits == 4'd9) begin   // stop bit vua xong
                    active <= 1'b0;
                    tx     <= 1'b1;
                end else begin             // 8 bit du lieu (LSB truoc), roi stop bit
                    tx    <= shreg[0];
                    shreg <= {1'b1, shreg[8:1]};
                end
            end else begin
                cnt <= cnt + 1'b1;
            end
        end
    end

endmodule
