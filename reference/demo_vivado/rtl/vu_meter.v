// ============================================================================
// vu_meter.v - Do muc am luong (bat dinh, tu giam) va xuat ra thanh LED.
// LED i sang khi dinh >= 2^(FIRST_BIT + STEP*i). STEP = 2 -> moi LED ~ 12 dB.
// ============================================================================
module vu_meter #(
    parameter N_LED     = 7,
    parameter FIRST_BIT = 8,
    parameter STEP      = 2
)(
    input  wire             clk,
    input  wire             rst,
    input  wire [23:0]      sample,      // mau 24 bit bu 2
    input  wire             valid,
    output wire [N_LED-1:0] bar
);

    wire [23:0] mag = sample[23] ? (~sample + 24'd1) : sample;

    reg [23:0] peak = 24'd0;
    always @(posedge clk) begin
        if (rst)
            peak <= 24'd0;
        else if (valid) begin
            if (mag > peak)
                peak <= mag;
            else if (peak != 24'd0)
                peak <= peak - (peak >> 12) - 24'd1;   // giam dan ~84 ms
        end
    end

    genvar i;
    generate
        for (i = 0; i < N_LED; i = i + 1) begin : g_bar
            assign bar[i] = |peak[23:FIRST_BIT + STEP*i];
        end
    endgenerate

endmodule
