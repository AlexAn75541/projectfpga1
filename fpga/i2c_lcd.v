`timescale 1ns/1ps

// HD44780 in 4-bit write mode through PCF8574: P7..P4=D7..D4, P3=BL,
// P2=E, P1=R/W, P0=RS. SDA and SCL need external 3.3 V pull-ups.
module i2c_lcd #(
    parameter integer CLK_HZ = 100000000,
    parameter [6:0] I2C_ADDR = 7'h27,
    parameter [6:0] ALT_I2C_ADDR = I2C_ADDR,
    parameter BACKLIGHT_ACTIVE_HIGH = 1'b1,
    parameter integer PAGE_MS = 2000,
    parameter BOOT_BANNER = 1'b0
)(
    input wire clk, rst,
    input wire text_commit, text_write,
    input wire [7:0] text_index, text_byte, text_length,
    inout wire scl, sda,
    output reg error
);
    localparam [7:0] MAX_TEXT = 8'd192;
    // Use 25 kHz SCL on hardware (100 kHz quarter-tick) for clean 3.3 V jumper margins;
    // keep 400 kHz quarter-tick for fast 1 MHz testbench clocks.
    localparam integer TICK_CYCLES = (CLK_HZ >= 10000000)
        ? ((CLK_HZ - 1) / 100000 + 1)
        : ((CLK_HZ - 1) / 400000 + 1);
    localparam integer TICK_BITS = (TICK_CYCLES > 1) ? $clog2(TICK_CYCLES) : 1;
    localparam integer STALL_TICKS = 800; // About 2 ms at the nominal quarter-bit tick.
    localparam integer MS_CYCLES = (CLK_HZ - 1) / 1000 + 1;
    localparam integer US_CYCLES = (CLK_HZ - 1) / 1000000 + 1;
    localparam integer PAGE_CYCLES = MS_CYCLES * PAGE_MS;
    localparam integer RETRY_CYCLES = MS_CYCLES * 100;
    localparam integer DELAY_BITS = $clog2((PAGE_CYCLES > RETRY_CYCLES ? PAGE_CYCLES : RETRY_CYCLES) + 1);

    reg scl_low, sda_low;
    assign scl = scl_low ? 1'b0 : 1'bz;
    assign sda = sda_low ? 1'b0 : 1'bz;

    (* ASYNC_REG = "TRUE" *) reg [1:0] scl_sync, sda_sync;
    reg [TICK_BITS-1:0] tick_count;
    wire tick = (tick_count == TICK_CYCLES - 1);
    always @(posedge clk) begin
        if (rst) begin
            scl_sync <= 0;
            sda_sync <= 0;
            tick_count <= 0;
        end else begin
            scl_sync <= {scl_sync[0], scl};
            sda_sync <= {sda_sync[0], sda};
            if (tick) tick_count <= 0;
            else tick_count <= tick_count + 1'b1;
        end
    end

    localparam [3:0] I_IDLE=0, I_START_WAIT=1, I_START_HOLD=2, I_START_LOW=3,
                     I_BIT_SETUP=4, I_BIT_RISE=5, I_BIT_HIGH=6, I_BIT_HOLD=7,
                     I_BIT_FALL=8, I_STOP_LOW=9, I_STOP_RISE=10, I_STOP_HIGH=11,
                     I_STOP_HOLD=12, I_STOP_RELEASE=13, I_STOP_CHECK=14;
    reg [3:0] i_state, bit_index;
    reg [2:0] remaining;
    reg [55:0] shifter;
    reg nack, bus_done, bus_failed;
    reg [$clog2(STALL_TICKS)-1:0] stall_count;
    wire bus_idle = (i_state == I_IDLE);
    wire bus_free = scl_sync[1] && sda_sync[1];
    wire bus_blocked = ((i_state == I_START_WAIT || i_state == I_STOP_CHECK) && !bus_free) ||
                       ((i_state == I_BIT_HIGH || i_state == I_STOP_HIGH) && !scl_sync[1]);

    localparam [2:0] L_INIT=0, L_DRAW=1, L_PAGE_DONE=2, L_HOLD=3, L_SEND=4, L_WAIT=5;
    reg [2:0] l_state, after_send;
    reg [47:0] payload;
    reg [2:0] payload_bytes;
    reg use_alt_addr;
    wire [6:0] active_addr = use_alt_addr ? ALT_I2C_ADDR : I2C_ADDR;

    // One START/address, three or six expander writes, then STOP. Sample ACKs
    // with SDA released. Time out a stuck line; never drive either line high.
    always @(posedge clk) begin
        bus_done <= 0;
        if (rst) begin
            i_state <= I_IDLE;
            scl_low <= 0;
            sda_low <= 0;
            stall_count <= 0;
            bit_index <= 0;
            remaining <= 0;
            shifter <= 0;
            nack <= 0;
            bus_failed <= 0;
        end else if (bus_idle) begin
            if (l_state == L_SEND) begin
                shifter <= {active_addr, 1'b0, payload};
                remaining <= payload_bytes;
                bit_index <= 0;
                nack <= 0;
                stall_count <= 0;
                i_state <= I_START_WAIT;
            end
        end else if (tick) begin
            if (bus_blocked) begin
                if (stall_count == STALL_TICKS - 1) begin
                    i_state <= I_IDLE;
                    scl_low <= 0;
                    sda_low <= 0;
                    bus_done <= 1;
                    bus_failed <= 1;
                end else stall_count <= stall_count + 1'b1;
            end else begin
                stall_count <= 0;
                case (i_state)
                    I_START_WAIT: begin sda_low <= 1; i_state <= I_START_HOLD; end
                    I_START_HOLD: i_state <= I_START_LOW;
                    I_START_LOW: begin scl_low <= 1; i_state <= I_BIT_SETUP; end
                    I_BIT_SETUP: begin
                        sda_low <= (bit_index != 8) && !shifter[55];
                        i_state <= I_BIT_RISE;
                    end
                    I_BIT_RISE: begin scl_low <= 0; i_state <= I_BIT_HIGH; end
                    I_BIT_HIGH: begin
                        if (bit_index == 8) nack <= sda_sync[1];
                        else shifter <= {shifter[54:0], 1'b0};
                        i_state <= I_BIT_HOLD;
                    end
                    // Allow a full high period even if a slave stretched SCL.
                    I_BIT_HOLD: i_state <= I_BIT_FALL;
                    I_BIT_FALL: begin
                        scl_low <= 1;
                        if (bit_index != 8) begin
                            bit_index <= bit_index + 1'b1;
                            i_state <= I_BIT_SETUP;
                        end else if (nack || remaining == 0) i_state <= I_STOP_LOW;
                        else begin
                            bit_index <= 0;
                            remaining <= remaining - 1'b1;
                            i_state <= I_BIT_SETUP;
                        end
                    end
                    I_STOP_LOW: begin sda_low <= 1; i_state <= I_STOP_RISE; end
                    I_STOP_RISE: begin scl_low <= 0; i_state <= I_STOP_HIGH; end
                    I_STOP_HIGH: i_state <= I_STOP_HOLD;
                    I_STOP_HOLD: i_state <= I_STOP_RELEASE;
                    I_STOP_RELEASE: begin sda_low <= 0; i_state <= I_STOP_CHECK; end
                    I_STOP_CHECK: begin
                        i_state <= I_IDLE;
                        bus_done <= 1;
                        bus_failed <= nack;
                    end
                    default: i_state <= I_IDLE;
                endcase
            end
        end
    end

    function [23:0] lcd_nibble;
        input [3:0] nibble;
        input rs;
        reg [7:0] port_value;
        begin
            port_value = {nibble, BACKLIGHT_ACTIVE_HIGH, 1'b0, 1'b0, rs};
            lcd_nibble = {port_value, port_value | 8'h04, port_value};
        end
    endfunction

    // Each commit swaps banks in one cycle. The producer must stage every
    // byte (0..length-1) before each commit, even for a shorter replacement.
    reg [7:0] text_mem [0:511];
    reg active_bank;
    always @(posedge clk) begin
        if (!rst && text_write && text_index < MAX_TEXT)
            text_mem[{~active_bank, text_index}] <= text_byte;
    end

    reg [7:0] active_length, page_base;
    reg pending, has_text;
    reg [5:0] slot;
    reg [3:0] init_step;
    reg [DELAY_BITS-1:0] delay_count, send_delay;
    reg [7:0] init_byte;
    wire [8:0] next_page = {1'b0, page_base} + 9'd32;
    wire [8:0] cell_index = {1'b0, page_base} + {3'b0, slot} - (slot < 17 ? 9'd1 : 9'd2);
    wire [7:0] current_char = text_mem[{active_bank, cell_index[7:0]}];
    function [7:0] banner_char(input [4:0] idx);
        case (idx)
            5'd0:  banner_char = "p";
            5'd1:  banner_char = "r";
            5'd2:  banner_char = "o";
            5'd3:  banner_char = "j";
            5'd4:  banner_char = "e";
            5'd5:  banner_char = "c";
            5'd6:  banner_char = "t";
            5'd7:  banner_char = "f";
            5'd8:  banner_char = "p";
            5'd9:  banner_char = "g";
            5'd10: banner_char = "a";
            5'd11: banner_char = "1";
            5'd16: banner_char = "R";
            5'd17: banner_char = "e";
            5'd18: banner_char = "a";
            5'd19: banner_char = "d";
            5'd20: banner_char = "y";
            5'd21: banner_char = ":";
            5'd22: banner_char = " ";
            5'd23: banner_char = "P";
            5'd24: banner_char = "T";
            5'd25: banner_char = "T";
            5'd26: banner_char = "/";
            5'd27: banner_char = "A";
            5'd28: banner_char = "u";
            5'd29: banner_char = "t";
            5'd30: banner_char = "o";
            default: banner_char = 8'h20;
        endcase
    endfunction
    wire [7:0] display_char = (BOOT_BANNER && !has_text)
        ? banner_char(cell_index[4:0])
        : ((cell_index < {1'b0, active_length} &&
            current_char >= 8'h20 && current_char <= 8'h7e) ? current_char : 8'h20);
    wire drawing_data = (slot != 0 && slot != 17);
    wire [7:0] draw_byte = drawing_data ? display_char : (slot == 0 ? 8'h80 : 8'hc0);
    always @* begin
        case (init_step)
            1, 2, 3: init_byte = 8'h30;
            4: init_byte = 8'h20;
            5: init_byte = 8'h28; // 4 bit, 2 lines, 5x8 dots
            6: init_byte = 8'h08; // Display off during setup
            7: init_byte = 8'h01; // Clear display
            8: init_byte = 8'h06; // Forward entry, no shift
            default: init_byte = 8'h0c; // Display on, no cursor/blink
        endcase
    end

    always @(posedge clk) begin
        if (rst) begin
            l_state <= L_INIT;
            after_send <= L_INIT;
            delay_count <= 50 * MS_CYCLES;
            send_delay <= 0;
            init_step <= 0;
            payload <= 0;
            payload_bytes <= 0;
            active_bank <= 0;
            active_length <= 0;
            page_base <= 0;
            pending <= 0;
            has_text <= 0;
            slot <= 0;
            error <= 0;
            use_alt_addr <= 0;
        end else begin
            if (text_commit) begin
                active_bank <= !active_bank;
                active_length <= (text_length > MAX_TEXT) ? MAX_TEXT : text_length;
                pending <= 1;
                has_text <= 1;
            end
            // Finish an in-flight LCD byte before restarting at the first page.
            if (pending && (l_state == L_DRAW || l_state == L_PAGE_DONE || l_state == L_HOLD)) begin
                pending <= text_commit;
                delay_count <= 0;
                page_base <= 0;
                slot <= 0;
                l_state <= L_DRAW;
            end else if (delay_count != 0) begin
                delay_count <= delay_count - 1'b1;
            end else case (l_state)
                L_INIT: begin
                    if (init_step == 10) begin
                        error <= 0;
                        page_base <= 0;
                        slot <= 0;
                        pending <= text_commit;
                        l_state <= L_DRAW;
                    end else begin
                        if (init_step == 0) begin
                            // Park E low and wait in case a failed transfer left it high.
                            payload <= {4'h0, BACKLIGHT_ACTIVE_HIGH, 3'b000, 40'b0};
                            payload_bytes <= 1;
                        end else begin
                            payload <= {lcd_nibble(init_byte[7:4], 1'b0), lcd_nibble(init_byte[3:0], 1'b0)};
                            payload_bytes <= (init_step < 5) ? 3'd3 : 3'd6;
                        end
                        case (init_step)
                            0, 7: send_delay <= 2 * MS_CYCLES;
                            1: send_delay <= 5 * MS_CYCLES;
                            2: send_delay <= 150 * US_CYCLES;
                            default: send_delay <= 0;
                        endcase
                        init_step <= init_step + 1'b1;
                        after_send <= L_INIT;
                        l_state <= L_SEND;
                    end
                end
                L_DRAW: begin
                    // Hard wrap after each 16 printable ASCII cells; pad with spaces.
                    payload <= {lcd_nibble(draw_byte[7:4], drawing_data), lcd_nibble(draw_byte[3:0], drawing_data)};
                    payload_bytes <= 6;
                    send_delay <= 0;
                    slot <= slot + 1'b1;
                    after_send <= (slot == 33) ? L_PAGE_DONE : L_DRAW;
                    l_state <= L_SEND;
                end
                L_PAGE_DONE: begin
                    if (active_length > 32) delay_count <= PAGE_CYCLES;
                    l_state <= L_HOLD;
                end
                L_HOLD: if (active_length > 32) begin
                    page_base <= (next_page < {1'b0, active_length}) ? next_page[7:0] : 8'd0;
                    slot <= 0;
                    l_state <= L_DRAW;
                end
                L_SEND: if (bus_idle) l_state <= L_WAIT;
                L_WAIT: if (bus_done) begin
                    if (bus_failed) begin
                        error <= 1;
                        if (init_step <= 4'd1 && ALT_I2C_ADDR != I2C_ADDR)
                            use_alt_addr <= !use_alt_addr;
                        init_step <= 0;
                        delay_count <= RETRY_CYCLES;
                        l_state <= L_INIT;
                    end else begin
                        delay_count <= send_delay;
                        l_state <= after_send;
                    end
                end
                default: l_state <= L_INIT;
            endcase
        end
    end
endmodule
