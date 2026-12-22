`timescale 1ns/1ps
module vb_uart_tx (
    input  wire       clk, rst,
    input  wire [7:0] data,
    input  wire       valid,
    output wire       ready,
    output reg        txd
);
    // 100 MHz * 144 / 15625 = 921600 baud.
    reg [13:0] phase;
    wire tick = phase >= 14'd15481;
    reg [3:0] bits_left;
    reg [8:0] shift;
    assign ready = bits_left == 0;

    always @(posedge clk) begin
        if (rst) begin
            phase <= 0;
            bits_left <= 0;
            shift <= 0;
            txd <= 1;
        end else if (ready) begin
            if (valid) begin
                phase <= 0;
                bits_left <= 10;
                shift <= {1'b1, data};
                txd <= 0;
            end
        end else begin
            phase <= tick ? phase - 14'd15481 : phase + 14'd144;
            if (tick) begin
                bits_left <= bits_left - 1'b1;
                txd <= shift[0];
                shift <= {1'b1, shift[8:1]};
            end
        end
    end
endmodule

module vb_uart_rx (
    input  wire       clk, rst, rxd,
    output reg  [7:0] data,
    output reg        valid, framing_error
);
    (* ASYNC_REG = "TRUE" *) reg [1:0] rx_sync;
    reg rx_prev;
    reg [13:0] phase;
    wire tick = phase >= 14'd15481;
    reg active;
    reg [3:0] bit_pos;
    reg [7:0] shift;

    always @(posedge clk) begin
        if (rst) begin
            rx_sync <= 2'b11;
            rx_prev <= 1;
            phase <= 0;
            active <= 0;
            bit_pos <= 0;
            shift <= 0;
            data <= 0;
            valid <= 0;
            framing_error <= 0;
        end else begin
            rx_sync <= {rx_sync[0], rxd};
            rx_prev <= rx_sync[1];
            valid <= 0;
            framing_error <= 0;
            if (!active) begin
                if (rx_prev && !rx_sync[1]) begin
                    phase <= 14'd7812; // Verify the start bit at its midpoint.
                    active <= 1;
                    bit_pos <= 0;
                end
            end else begin
                phase <= tick ? phase - 14'd15481 : phase + 14'd144;
                if (tick) begin
                    bit_pos <= bit_pos + 1'b1;
                    case (bit_pos)
                        0: if (rx_sync[1]) active <= 0;
                        9: begin
                            active <= 0;
                            valid <= rx_sync[1];
                            framing_error <= !rx_sync[1];
                            data <= shift;
                        end
                        default: shift <= {rx_sync[1], shift[7:1]};
                    endcase
                end
            end
        end
    end
endmodule
