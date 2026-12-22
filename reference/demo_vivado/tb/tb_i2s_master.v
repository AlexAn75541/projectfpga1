// ============================================================================
// tb_i2s_master.v - Testbench (Vivado Simulator), thay cho tb_i2s_inmp441_rx.v
// 1) Mo hinh INMP441 gui mau co dinh -> kiem tra huong NHAN.
// 2) Huong PHAT duoc noi vong vao mot i2s_master thu hai (chay dong bo)
//    -> kiem tra du lieu ra DIN dung dinh dang I2S.
// ============================================================================
`timescale 1ns / 1ps

module tb_i2s_master;

    reg clk = 0;
    reg rst = 1;
    always #5 clk = ~clk;                 // 100 MHz

    localparam [23:0] L_VAL  = 24'h123456;
    localparam [23:0] R_VAL  = 24'hABCDEF;
    localparam [23:0] TX_L   = 24'h654321;
    localparam [23:0] TX_R   = 24'h8F0E1D;

    wire        sck, ws, dout;
    reg         sd = 0;
    wire signed [23:0] left_data, right_data;
    wire        left_valid, right_valid, tx_req;

    i2s_master #(.CLK_DIV_HALF(16)) dut (
        .clk(clk), .rst(rst),
        .i2s_sck(sck), .i2s_ws(ws), .i2s_sd(sd), .i2s_dout(dout),
        .left_data(left_data),   .left_valid(left_valid),
        .right_data(right_data), .right_valid(right_valid),
        .tx_left(TX_L), .tx_right(TX_R), .tx_req(tx_req)
    );

    // bo nhan thu 2 doc lai DIN cua dut
    wire        sck2, ws2, dout2, req2;
    wire signed [23:0] lb_left, lb_right;
    wire        lb_lv, lb_rv;

    i2s_master #(.CLK_DIV_HALF(16)) loopback (
        .clk(clk), .rst(rst),
        .i2s_sck(sck2), .i2s_ws(ws2), .i2s_sd(dout), .i2s_dout(dout2),
        .left_data(lb_left),   .left_valid(lb_lv),
        .right_data(lb_right), .right_valid(lb_rv),
        .tx_left(24'd0), .tx_right(24'd0), .tx_req(req2)
    );

    // ---- mo hinh microphone ----
    reg     ws_q = 0, ws_last = 0;
    integer k = 99;
    always @(posedge sck) ws_q <= ws;
    always @(negedge sck) begin
        ws_last <= ws_q;
        if (ws_q != ws_last) k = 0; else k = k + 1;
        if (k < 24) sd <= #5 (ws_q ? R_VAL[23-k] : L_VAL[23-k]);
        else        sd <= #5 1'b0;
    end

    // ---- kiem tra ----
    integer nl = 0, nr = 0, nlb = 0, nrb = 0, errors = 0;
    always @(posedge clk) begin
        if (left_valid)  begin nl = nl + 1;
            if (nl > 1 && left_data !== L_VAL)  begin errors = errors + 1; $display("LOI mic trai: %h", left_data); end end
        if (right_valid) begin nr = nr + 1;
            if (nr > 1 && right_data !== R_VAL) begin errors = errors + 1; $display("LOI mic phai: %h", right_data); end end
        if (lb_lv) begin nlb = nlb + 1;
            if (nlb > 2 && lb_left !== TX_L)  begin errors = errors + 1; $display("LOI phat trai: %h", lb_left); end end
        if (lb_rv) begin nrb = nrb + 1;
            if (nrb > 2 && lb_right !== TX_R) begin errors = errors + 1; $display("LOI phat phai: %h", lb_right); end end
    end

    initial begin
        #100 rst = 0;
        wait (nl >= 6 && nr >= 6 && nlb >= 6 && nrb >= 6);
        if (errors == 0) $display("PASS: thu va phat I2S deu dung");
        else             $display("FAIL: %0d loi", errors);
        $finish;
    end

endmodule
