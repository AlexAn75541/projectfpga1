`timescale 1ns/1ps
module vb_fifo #(
    parameter integer ADDR_W = 9
) (
    input  wire              clk, rst,
    input  wire              push, pop,
    input  wire [15:0]       data_in,
    output wire [15:0]       data_out,
    output reg  [ADDR_W:0]   level
);
    (* ram_style = "block" *) reg [15:0] mem [0:(1<<ADDR_W)-1];
    reg [ADDR_W-1:0] rd_ptr, wr_ptr;
    wire take = pop && level != 0;
    wire put = push && (!level[ADDR_W] || take);
    wire [ADDR_W-1:0] rd_next = rd_ptr + {{(ADDR_W-1){1'b0}}, take};

    reg [15:0] ram_data, bypass_data;
    reg bypass;
    // Prefetch the next head. Forward on a same-address write (including first
    // push and replacement of the last entry); RAM collision mode is irrelevant.
    always @(posedge clk) begin
        ram_data <= mem[rd_next];
        if (put && !rst) mem[wr_ptr] <= data_in;
    end
    assign data_out = bypass ? bypass_data : ram_data;

    always @(posedge clk) begin
        if (rst) begin
            rd_ptr <= 0;
            wr_ptr <= 0;
            level <= 0;
            bypass <= 0;
        end else begin
            rd_ptr <= rd_next;
            bypass <= put && wr_ptr == rd_next;
            if (put) begin
                wr_ptr <= wr_ptr + 1'b1;
                bypass_data <= data_in;
            end
            case ({put, take})
                2'b10: level <= level + 1'b1;
                2'b01: level <= level - 1'b1;
                default: ;
            endcase
        end
    end
endmodule
