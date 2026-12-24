`timescale 1ns/1ps
// Peak-hold VU meter for 16-bit signed PCM at 16 kHz (~64 ms decay).
// Two-stage pipelined so upstream combinational sample paths easily meet 100 MHz.
// Adapted from reference/demo_vivado/rtl/vu_meter.v.
module vb_vu_meter #(
    parameter integer N_LED     = 6,
    parameter integer FIRST_BIT = 4,
    parameter integer STEP      = 2
) (
    input  wire             clk,
    input  wire             rst,
    input  wire [15:0]      sample,
    input  wire             valid,
    output wire [N_LED-1:0] bar
);
    // Stage 1: register raw sample to break upstream combinational paths.
    reg [15:0] sample_q = 16'd0;
    reg        valid_q  = 1'b0;

    // Stage 2: compute unsigned magnitude and update peak-hold value.
    wire [15:0] mag = (sample_q == 16'h8000) ? 16'h7fff :
                      (sample_q[15] ? (~sample_q + 16'd1) : sample_q);
    reg [15:0] mag_q   = 16'd0;
    reg        valid_m = 1'b0;

    reg [15:0] peak = 16'd0;
    always @(posedge clk) begin
        if (rst) begin
            sample_q <= 16'd0;
            valid_q  <= 1'b0;
            mag_q    <= 16'd0;
            valid_m  <= 1'b0;
            peak     <= 16'd0;
        end else begin
            sample_q <= sample;
            valid_q  <= valid;
            mag_q    <= mag;
            valid_m  <= valid_q;
            if (valid_m) begin
                if (mag_q > peak)
                    peak <= mag_q;
                else if (peak != 16'd0)
                    peak <= peak - (peak >> 10) - 16'd1;
            end
        end
    end

    genvar i;
    generate
        for (i = 0; i < N_LED; i = i + 1) begin : g_bar
            assign bar[i] = |peak[15 : FIRST_BIT + STEP*i];
        end
    endgenerate
endmodule
