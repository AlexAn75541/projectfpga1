`timescale 1ns/1ps

module tb_i2c_lcd;
    reg clk = 0;
    always #500 clk = ~clk;

    reg rst = 1;
    reg text_commit = 0, text_write = 0;
    reg [7:0] text_index = 0, text_byte = 0, text_length = 0;
    tri1 scl, sda;
    wire error;
    reg present = 0, ack_low = 0, stall_scl = 0, stall_sda = 0;
    assign scl = stall_scl ? 1'b0 : 1'bz;
    assign sda = (ack_low || stall_sda) ? 1'b0 : 1'bz;

    i2c_lcd #(.CLK_HZ(1_000_000), .PAGE_MS(10)) dut (.*);

    reg in_transfer = 0;
    reg [7:0] received = 0;
    integer bits = 0, byte_num = 0, nacks = 0;
    reg reject_payload = 0;

    reg [7:0] last_pcf = 8'hff;
    reg restart_model = 0, parked = 0;
    integer boot_nibbles = 0, init_commands = 0, cell_addr = -1;
    reg half_byte = 0;
    reg [3:0] upper;
    reg [7:0] screen [0:31];
    integer pages_seen = 0;

    // Decode only writes the backpack acknowledged. Latch LCD nibbles on E falling.
    task automatic pcf_write(input reg [7:0] value);
        reg [7:0] lcd_byte;
        begin
            if (value[3] !== 1 || value[1] !== 0)
                $fatal(1, "Expected backlight on and LCD write mode: %h", value);
            if (!parked) begin
                if (value !== 8'h08) $fatal(1, "First write did not park LCD E low: %h", value);
                parked = 1;
            end else if (value[2] != last_pcf[2] && {value[7:4], value[0]} !== {last_pcf[7:4], last_pcf[0]})
                $fatal(1, "LCD data/RS changed on E edge");
            else if (last_pcf[2] && !value[2]) begin
                if (boot_nibbles < 4) begin
                    if (value[0] !== 0 || value[7:4] !== ((boot_nibbles == 3) ? 4'h2 : 4'h3))
                        $fatal(1, "Bad LCD startup nibble %0d: %h", boot_nibbles, value);
                    boot_nibbles = boot_nibbles + 1;
                end else if (!half_byte) begin
                    upper = value[7:4];
                    half_byte = 1;
                end else begin
                    lcd_byte = {upper, value[7:4]};
                    half_byte = 0;
                    if (init_commands < 5) begin
                        if (value[0] !== 0 || lcd_byte !== init_cmd(init_commands))
                            $fatal(1, "Bad LCD init command %0d: %h", init_commands, lcd_byte);
                        init_commands = init_commands + 1;
                    end else if (!value[0]) begin
                        if (lcd_byte === 8'h80) cell_addr = 0;
                        else if (lcd_byte === 8'hc0) cell_addr = 16;
                        else $fatal(1, "Unexpected LCD command: %h", lcd_byte);
                    end else begin
                        if (cell_addr < 0 || cell_addr >= 32) $fatal(1, "LCD write outside visible DDRAM");
                        screen[cell_addr] = lcd_byte;
                        if (cell_addr == 31) pages_seen = pages_seen + 1;
                        cell_addr = cell_addr + 1;
                    end
                end
            end
            last_pcf = value;
        end
    endtask

    function automatic [7:0] init_cmd(input integer index);
        case (index)
            0: init_cmd = 8'h28;
            1: init_cmd = 8'h08;
            2: init_cmd = 8'h01;
            3: init_cmd = 8'h06;
            4: init_cmd = 8'h0c;
            default: init_cmd = 8'hxx;
        endcase
    endfunction

    always @(posedge restart_model) begin
        parked = 0;
        boot_nibbles = 0;
        init_commands = 0;
        half_byte = 0;
        cell_addr = -1;
    end

    always @(negedge sda) if (!rst && scl === 1'b1) begin
        in_transfer = 1;
        bits = 0;
        byte_num = 0;
    end
    always @(posedge sda) if (scl === 1'b1) begin
        in_transfer = 0;
        ack_low = 0;
    end
    always @(posedge scl) if (in_transfer) begin
        if (bits < 8) begin
            received = {received[6:0], sda};
            bits = bits + 1;
        end else if (bits == 8) begin
            if (byte_num == 0 && received !== 8'h4e)
                $fatal(1, "Expected PCF8574 write address 0x4e, got %h", received);
            if (sda === 1'b0 && ack_low) begin
                if (byte_num != 0) pcf_write(received);
            end else if (sda === 1'b1 && !ack_low) begin
                nacks = nacks + 1;
            end else $fatal(1, "Invalid ACK level: %b", sda);
            bits = 9;
        end
    end
    always @(negedge scl) if (in_transfer) begin
        if (bits == 8) ack_low = present && !(reject_payload && byte_num == 3);
        if (bits == 9) begin
            ack_low = 0;
            byte_num = byte_num + 1;
            bits = 0;
        end
    end

    always @(posedge clk) if (!rst && ($isunknown(scl) || $isunknown(sda)))
        $fatal(1, "Contended/unresolved I2C bus");

    function automatic [7:0] sample_char(input integer index);
        sample_char = 8'h21 + (index % 94);
    endfunction

    task automatic stage(input integer length);
        for (integer i = 0; i < length; i = i + 1) begin
            @(negedge clk);
            text_write = 1;
            text_index = i;
            text_byte = sample_char(i);
        end
        @(negedge clk);
        text_write = 0;
    endtask

    task automatic commit(input [7:0] length);
        @(negedge clk);
        text_length = length;
        text_commit = 1;
        @(negedge clk);
        text_commit = 0;
    endtask

    task automatic check_page(input integer base, input integer length, input integer number);
        reg [7:0] expected;
        while (pages_seen < number) @(pages_seen);
        if (pages_seen != number) $fatal(1, "Missed page %0d", number);
        for (integer i = 0; i < 32; i = i + 1) begin
            expected = base + i < length ? sample_char(base + i) : 8'h20;
            if (screen[i] !== expected)
                $fatal(1, "Page %0d cell %0d: expected %h got %h", number, i, expected, screen[i]);
        end
    endtask

    initial begin
        repeat (4) @(negedge clk);
        rst = 0;
        stage(35);
        commit(35);
        wait (nacks == 1);
        wait (error === 1'b1);
        if (scl !== 1'b1 || sda !== 1'b1) $fatal(1, "Bus not released after address NACK");
        present = 1;
        // Stretch the first real transaction for less than the timeout.
        @(negedge scl);
        stall_scl = 1;
        repeat (20) @(negedge clk);
        stall_scl = 0;
        check_page(0, 35, 1);
        if (error !== 0) $fatal(1, "Valid clock stretch prevented recovery");
        // Stage a replacement without committing: the active buffer must not change.
        stage(192);
        check_page(32, 35, 2);
        check_page(0, 35, 3);
        commit(192);
        for (integer p = 0; p < 6; p = p + 1) check_page(32 * p, 192, 4 + p);
        check_page(0, 192, 10);
        stage(1);
        commit(1);
        check_page(0, 1, 11);
        commit(0);
        check_page(0, 0, 12);
        wait (in_transfer == 0);
        // Hold the clock low before a new page and commit while the display is offline.
        @(negedge clk);
        stall_scl = 1;
        stall_sda = 1;
        stage(3);
        commit(3);
        wait (error === 1'b1);
        @(negedge clk);
        stall_sda = 0;
        stall_scl = 0;
        restart_model = 1;
        check_page(0, 3, 13);
        if (error !== 0) $fatal(1, "Error did not clear after stalled-bus reinitialization");
        wait (in_transfer == 0);
        // Reject a payload byte after E goes high; recovery must park it low.
        @(negedge clk);
        reject_payload = 1;
        stage(2);
        commit(2);
        wait (nacks == 2);
        wait (error === 1'b1);
        if (!last_pcf[2] || scl !== 1'b1 || sda !== 1'b1)
            $fatal(1, "Expected a payload NACK with LCD E high and I2C bus released");
        @(negedge clk);
        reject_payload = 0;
        restart_model = 0;
        #1 restart_model = 1;
        check_page(0, 2, 14);
        if (error !== 0) $fatal(1, "Error did not clear after payload NACK recovery");
        $display("PASS: PCF8574 address/ACK, LCD init, staged 192-byte paging, blank padding, address/data NACK and stalled-bus recovery");
        $finish;
    end

    initial begin
        #1_500_000_000;
        $fatal(1, "LCD watchdog: pages=%0d NACKs=%0d error=%b", pages_seen, nacks, error);
    end
endmodule
