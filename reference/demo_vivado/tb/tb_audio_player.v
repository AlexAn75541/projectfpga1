// ============================================================================
// tb_audio_player.v - Testbench (Vivado Simulator) cho audio_player
// Gui lenh xoa FIFO + vai mau qua UART (2 Mbaud), co chen byte rac,
// roi doc ra bang play_req va kiem tra; dong thoi kiem tra xung credit.
// ============================================================================
`timescale 1ns / 1ps

module tb_audio_player;

    reg clk = 0;
    reg rst = 1;
    always #5 clk = ~clk;                 // 100 MHz

    localparam BIT_NS = 500;              // 2 Mbaud

    reg         rxd = 1'b1;
    reg         play_req = 1'b0;
    wire        credit;
    wire [23:0] play_sample;
    wire        play_valid, fifo_empty, overflow;

    audio_player #(
        .CLKS_PER_BIT(50), .ADDR_W(4), .CREDIT_SHIFT(1)   // credit moi 2 mau
    ) dut (
        .clk(clk), .rst(rst), .enable(1'b1),
        .uart_rxd(rxd), .credit(credit),
        .play_req(play_req), .play_sample(play_sample), .play_valid(play_valid),
        .fifo_empty(fifo_empty), .overflow(overflow)
    );

    task uart_send(input [7:0] b);
        integer i;
        begin
            rxd = 1'b0; #(BIT_NS);
            for (i = 0; i < 8; i = i + 1) begin rxd = b[i]; #(BIT_NS); end
            rxd = 1'b1; #(BIT_NS);
        end
    endtask

    task send_sample(input [23:0] s);
        begin
            uart_send({1'b1, s[23:17]});
            uart_send({1'b0, s[16:10]});
            uart_send({1'b0, s[9:3]});
        end
    endtask

    task pull(output [23:0] got);
        begin
            @(posedge clk) play_req <= 1'b1;
            @(posedge clk) play_req <= 1'b0;
            @(posedge play_valid); @(negedge clk);
            got = play_sample;
        end
    endtask

    // dem so xung credit
    integer credits = 0;
    always @(posedge clk) if (!rst && credit) credits = credits + 1;

    localparam [23:0] S0 = 24'h123450, S1 = 24'hFEDCB8, S2 = 24'h00ABC8, S3 = 24'h800008;
    reg [23:0] got;
    integer errors = 0;

    initial begin
        #200 rst = 0;
        #1000;
        uart_send(8'h7F);                 // lenh xoa FIFO
        send_sample(S0);
        uart_send(8'h85);                 // byte dau "mo coi" -> phai bi bo qua
        send_sample(S1);
        uart_send(8'h33);                 // byte rac don le
        send_sample(S2);
        send_sample(S3);
        #2000;

        pull(got); if (got !== S0) begin errors = errors + 1; $display("LOI mau 0: %h", got); end
        pull(got); if (got !== S1) begin errors = errors + 1; $display("LOI mau 1: %h", got); end
        pull(got); if (got !== S2) begin errors = errors + 1; $display("LOI mau 2: %h", got); end
        pull(got); if (got !== S3) begin errors = errors + 1; $display("LOI mau 3: %h", got); end
        pull(got); if (got !== 24'd0) begin errors = errors + 1; $display("LOI khi FIFO rong: %h", got); end
        if (!fifo_empty) begin errors = errors + 1; $display("LOI: FIFO chua rong"); end

        #20000;
        if (credits != 2) begin errors = errors + 1; $display("LOI: %0d credit (mong doi 2)", credits); end

        if (errors == 0) $display("PASS: audio_player nhan, dem va tra mau dung");
        else             $display("FAIL: %0d loi", errors);
        $finish;
    end

endmodule
