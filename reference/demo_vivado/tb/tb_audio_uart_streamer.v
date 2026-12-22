// ============================================================================
// tb_audio_uart_streamer.v - Testbench (Vivado Simulator)
// Dua mau mic dung nhip 48.8 kHz va nhieu xung credit (day hon thuc te),
// giai ma duong UART o 2 Mbaud va kiem tra:
//   - moi mau mic den dung thu tu, dung gia tri, khong mat mau
//   - byte credit chi nam giua cac goi va dem du
// ============================================================================
`timescale 1ns / 1ps

module tb_audio_uart_streamer;

    reg clk = 0;
    reg rst = 1;
    always #5 clk = ~clk;                 // 100 MHz

    localparam BIT_NS    = 500;           // 2 Mbaud
    localparam N_SAMPLES = 40;

    reg  [23:0] sample = 0;
    reg         sample_valid = 0;
    reg         credit_req = 0;
    wire        txd, overflow;

    audio_uart_streamer #(.CLKS_PER_BIT(50)) dut (
        .clk(clk), .rst(rst),
        .sample(sample), .sample_valid(sample_valid),
        .credit_req(credit_req),
        .uart_txd(txd), .overflow(overflow)
    );

    function [23:0] pattern(input integer n);
        pattern = (n * 24'h01F3A7) ^ 24'hA5A5A5;
    endfunction

    // ---- nguon mau: 1 mau / 2048 clk; credit moi 3 mau ----
    integer n_sent = 0, n_credit_sent = 0;
    initial begin
        #200 rst = 0;
        repeat (100) @(posedge clk);
        while (n_sent < N_SAMPLES) begin
            sample <= pattern(n_sent);
            sample_valid <= 1;
            if (n_sent % 3 == 1) begin credit_req <= 1; n_credit_sent = n_credit_sent + 1; end
            @(posedge clk);
            sample_valid <= 0;
            credit_req <= 0;
            n_sent = n_sent + 1;
            repeat (2047) @(posedge clk);
        end
    end

    // ---- giai ma UART + phan tich goi ----
    integer st = 0, n_rx = 0, n_credit_rx = 0, errors = 0, i;
    reg [7:0]  b;
    reg [6:0]  b0, b1;
    reg [23:0] expv;

    initial begin
        forever begin
            @(negedge txd);
            #(BIT_NS / 2);
            if (txd == 0) begin
                for (i = 0; i < 8; i = i + 1) begin #(BIT_NS); b[i] = txd; end
                #(BIT_NS);
                if (txd != 1) begin errors = errors + 1; $display("LOI stop bit"); end
                if (b[7]) begin
                    if (st != 0) begin errors = errors + 1; $display("LOI: goi bi cat ngang"); end
                    b0 = b[6:0]; st = 1;
                end else if (st == 1) begin b1 = b[6:0]; st = 2; end
                else if (st == 2) begin
                    expv = pattern(n_rx);
                    if ({b0, b1, b[6:0]} !== expv[23:3]) begin
                        errors = errors + 1;
                        $display("LOI mau %0d: %h, mong doi %h", n_rx, {b0, b1, b[6:0]}, expv[23:3]);
                    end
                    n_rx = n_rx + 1; st = 0;
                end else if (b == 8'h4B) n_credit_rx = n_credit_rx + 1;
                else begin errors = errors + 1; $display("LOI byte la %h", b); end
            end
        end
    end

    initial begin
        wait (n_sent == N_SAMPLES);
        repeat (6000) @(posedge clk);
        if (n_rx != N_SAMPLES)          begin errors = errors + 1; $display("LOI: nhan %0d/%0d mau", n_rx, N_SAMPLES); end
        if (n_credit_rx != n_credit_sent) begin errors = errors + 1; $display("LOI: %0d/%0d credit", n_credit_rx, n_credit_sent); end
        if (overflow)                   begin errors = errors + 1; $display("LOI: overflow"); end
        if (errors == 0) $display("PASS: %0d mau va %0d credit dung", n_rx, n_credit_rx);
        else             $display("FAIL: %0d loi", errors);
        $finish;
    end

endmodule
