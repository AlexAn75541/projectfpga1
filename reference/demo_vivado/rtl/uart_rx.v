// ============================================================================
// uart_rx.v - Bo nhan UART 8N1 don gian
// CLKS_PER_BIT = f_clk / baud. Mac dinh 100 MHz / 2 Mbaud = 50.
// ============================================================================
module uart_rx #(
    parameter CLKS_PER_BIT = 50
)(
    input  wire       clk,
    input  wire       rst,
    input  wire       rxd,       // <- chan RsRx
    output reg  [7:0] data,
    output reg        valid      // xung 1 chu ky khi nhan xong 1 byte hop le
);

    localparam CW = (CLKS_PER_BIT > 1) ? $clog2(CLKS_PER_BIT) : 1;

    localparam S_IDLE  = 2'd0,
               S_START = 2'd1,
               S_DATA  = 2'd2,
               S_STOP  = 2'd3;

    reg [1:0]    state;
    reg [1:0]    sync;
    reg [CW-1:0] cnt;
    reg [2:0]    bitn;
    reg [7:0]    shreg;

    wire r = sync[1];

    always @(posedge clk) begin
        if (rst) begin
            state <= S_IDLE;
            sync  <= 2'b11;
            cnt   <= 0;
            bitn  <= 3'd0;
            shreg <= 8'd0;
            data  <= 8'd0;
            valid <= 1'b0;
        end else begin
            sync  <= {sync[0], rxd};
            valid <= 1'b0;

            case (state)
                S_IDLE: begin
                    cnt <= 0;
                    if (!r) state <= S_START;
                end

                S_START: begin                      // doi den giua start bit
                    if (cnt == CLKS_PER_BIT/2 - 1) begin
                        cnt  <= 0;
                        bitn <= 3'd0;
                        state <= r ? S_IDLE : S_DATA;   // nhieu -> bo qua
                    end else
                        cnt <= cnt + 1'b1;
                end

                S_DATA: begin                       // lay mau giua moi bit
                    if (cnt == CLKS_PER_BIT - 1) begin
                        cnt   <= 0;
                        shreg <= {r, shreg[7:1]};   // LSB truoc
                        if (bitn == 3'd7) state <= S_STOP;
                        else              bitn  <= bitn + 3'd1;
                    end else
                        cnt <= cnt + 1'b1;
                end

                S_STOP: begin
                    if (cnt == CLKS_PER_BIT - 1) begin
                        cnt   <= 0;
                        state <= S_IDLE;
                        if (r) begin                // stop bit dung
                            data  <= shreg;
                            valid <= 1'b1;
                        end
                    end else
                        cnt <= cnt + 1'b1;
                end
            endcase
        end
    end

endmodule
