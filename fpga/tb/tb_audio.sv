`timescale 1ns/1ps
module tb_audio;
    reg clk = 0;
    always #5 clk = ~clk;
    reg rst = 1;
    reg mic_sd = 0;
    wire bclk, ws, din, mic_valid, play_req;
    wire [15:0] mic_sample;
    reg [15:0] play_sample = 16'h8001;

    vb_audio dut (clk, rst, mic_sd, bclk, ws, din, mic_sample, mic_valid,
                  play_req, play_sample);

    localparam [23:0] LEFT = 24'hA56327, RIGHT = 24'h594BDE;
    integer slot = 31;
    reg channel = 1;
    integer left_slots = 0, right_slots = 0, captured = 0, frames = 0;
    reg [15:0] expected_play;
    time last_edge = 0, first_left = 0;
    time delta;

    always @(bclk) if (!rst) begin
        if (last_edge != 0) begin
            delta = $time - last_edge;
            if (delta != 480 && delta != 490) $fatal(1, "BCLK half-period %0d ns", delta);
        end
        last_edge = $time;
    end

    // Advance the source on falling BCLK only, independently of the DUT counters.
    always @(negedge bclk) if (!rst) begin
        #1;
        if (ws != channel) begin
            if (slot != 31) $fatal(1, "WS edge at slot %0d", slot);
            slot = 0;
            channel = ws;
            if (!ws) begin
                if (first_left == 0) first_left = $time;
                if ($time - first_left != 62500 * frames) $fatal(1, "Wrong sample period");
                frames = frames + 1;
                expected_play = play_sample;
                play_sample = play_sample + 16'h1537; // must not affect the right copy
            end
        end else slot = slot + 1;
        mic_sd = (slot >= 1 && slot <= 24) ? (channel ? RIGHT[24-slot] : LEFT[24-slot]) : 1'b1;
    end

    always @(posedge bclk) if (!rst && frames > 0) begin
        if (slot < 0 || slot > 31) $fatal(1, "Invalid slot %0d", slot);
        if (din !== ((slot >= 1 && slot <= 16) ? expected_play[16-slot] : 1'b0))
            $fatal(1, "I2S TX bit mismatch, channel %0d slot %0d", channel, slot);
        if (slot == 31) begin
            if (channel) right_slots = right_slots + 1;
            else left_slots = left_slots + 1;
        end
    end

    always @(posedge clk) if (!rst && mic_valid) begin
        if (channel || mic_sample !== LEFT[23:8]) $fatal(1, "I2S RX mismatch %04x", mic_sample);
        captured = captured + 1;
    end

    initial begin
        repeat (5) @(negedge clk);
        rst = 0;
        wait (right_slots == 6);
        if (left_slots != 6 || captured != 6) $fatal(1, "Unexpected sample count");
        $display("tb_audio PASS");
        $finish;
    end
    initial #500000 $fatal(1, "tb_audio watchdog");
endmodule
