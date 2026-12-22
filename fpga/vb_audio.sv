`timescale 1ns/1ps
module vb_audio (
    input  wire        clk, rst, mic_sd,
    output reg         bclk, ws, din,
    output reg  [15:0] mic_sample,
    output reg         mic_valid,
    output wire        play_req,
    input  wire [15:0] play_sample
);
    // 100 MHz * 64 / 3125 = 2.048 MHz half-ticks; no fabric-derived clocks.
    reg [11:0] phase;
    wire half_tick = phase >= 12'd3061;
    reg [5:0] bit_pos;
    wire [5:0] next_bit = bit_pos + 6'd1;
    (* ASYNC_REG = "TRUE" *) reg [1:0] sd_sync;
    reg [14:0] mic_shift;
    reg [15:0] play_hold, play_shift;

    // Sample is accepted exactly when the left slot begins, then held for right.
    assign play_req = half_tick && bclk && next_bit == 6'd0;

    always @(posedge clk) begin
        if (rst) begin
            phase <= 0;
            bclk <= 1;
            ws <= 1;
            din <= 0;
            bit_pos <= 63;
            sd_sync <= 0;
            mic_shift <= 0;
            mic_sample <= 0;
            mic_valid <= 0;
            play_hold <= 0;
            play_shift <= 0;
        end else begin
            sd_sync <= {sd_sync[0], mic_sd};
            mic_valid <= 0;
            phase <= half_tick ? phase - 12'd3061 : phase + 12'd64;
            if (half_tick) begin
                bclk <= !bclk;
                if (bclk) begin
                    bit_pos <= next_bit;
                    ws <= next_bit[5];
                    din <= 0;
                    if (next_bit == 0) begin
                        play_hold <= play_sample;
                        play_shift <= play_sample;
                    end else if (next_bit == 32) begin
                        play_shift <= play_hold;
                    end else if (next_bit[4:0] <= 16) begin
                        // Philips I2S: position 0 is the one-bit WS lead.
                        din <= play_shift[15];
                        play_shift <= {play_shift[14:0], 1'b0};
                    end
                end else if (bit_pos >= 1 && bit_pos <= 16) begin
                    mic_shift <= {mic_shift[13:0], sd_sync[1]};
                    if (bit_pos == 16) begin
                        mic_sample <= {mic_shift, sd_sync[1]};
                        mic_valid <= 1;
                    end
                end
            end
        end
    end
endmodule
