`timescale 1ns/1ps
module vb_crc16_byte (
    input  wire [15:0] crc,
    input  wire [7:0]  data,
    output reg  [15:0] next_crc
);
    integer i;
    always @* begin
        next_crc = crc ^ {data, 8'h00};
        for (i = 0; i < 8; i = i + 1)
            next_crc = (next_crc << 1) ^ (next_crc[15] ? 16'h1021 : 16'h0000);
    end
endmodule

module vb_frame_rx #(
    parameter integer BYTE_TIMEOUT_CLKS = 500000
) (
    input  wire        clk, rst,
    input  wire [7:0]  data,
    input  wire        byte_valid, byte_error,
    input  wire        hold_payload,
    input  wire [8:0]  read_index,
    output wire [7:0]  read_data,
    output reg         frame_valid, bad_frame, payload_saved, ascii_only,
    output reg  [7:0]  frame_type, frame_turn,
    output reg  [15:0] frame_seq, frame_len
);
    localparam [3:0] SYNC_A = 0, SYNC_B = 1, TYPE = 2, TURN = 3, SEQ_LO = 4,
                     SEQ_HI = 5, LEN_LO = 6, LEN_HI = 7, PAYLOAD = 8,
                     CRC_LO = 9, CRC_HI = 10;
    localparam integer TIMEOUT_W = $clog2(BYTE_TIMEOUT_CLKS + 1);
    localparam [TIMEOUT_W-1:0] TIMEOUT_LAST = TIMEOUT_W'(BYTE_TIMEOUT_CLKS - 1);
    reg [3:0] state;
    reg [TIMEOUT_W-1:0] gap;
    reg [8:0] write_index;
    reg [7:0] crc_lo;
    reg [15:0] crc;
    wire [15:0] next_crc;
    wire [15:0] full_len = {data, frame_len[7:0]};
    (* ram_style = "distributed" *) reg [7:0] payload [0:511];
    vb_crc16_byte crc_step (crc, data, next_crc);

    assign read_data = payload[read_index];
    always @(posedge clk)
        if (!rst && byte_valid && !byte_error && state == PAYLOAD && payload_saved)
            payload[write_index] <= data;

    always @(posedge clk) begin
        if (rst) begin
            state <= SYNC_A;
            gap <= 0;
            crc <= 16'hFFFF;
            crc_lo <= 0;
            write_index <= 0;
            frame_valid <= 0;
            bad_frame <= 0;
            payload_saved <= 0;
            ascii_only <= 0;
            frame_type <= 0;
            frame_turn <= 0;
            frame_seq <= 0;
            frame_len <= 0;
        end else begin
            frame_valid <= 0;
            bad_frame <= 0;
            if (byte_error) begin
                state <= SYNC_A;
                gap <= 0;
            end else if (byte_valid) begin
                gap <= 0;
                if (state >= TYPE && state <= PAYLOAD) crc <= next_crc;
                case (state)
                    SYNC_A: if (data == 8'hA5) state <= SYNC_B;
                    SYNC_B: begin
                        if (data == 8'h5A) begin
                            state <= TYPE;
                            crc <= 16'hFFFF;
                        end else if (data != 8'hA5) state <= SYNC_A;
                    end
                    // A pending commit locks the RAM, not the parser: an empty
                    // ABORT can still be received during FIFO backpressure.
                    TYPE: begin
                        frame_type <= data;
                        payload_saved <= !hold_payload;
                        ascii_only <= 1;
                        state <= TURN;
                    end
                    TURN: begin frame_turn <= data; state <= SEQ_LO; end
                    SEQ_LO: begin frame_seq[7:0] <= data; state <= SEQ_HI; end
                    SEQ_HI: begin frame_seq[15:8] <= data; state <= LEN_LO; end
                    LEN_LO: begin frame_len[7:0] <= data; state <= LEN_HI; end
                    LEN_HI: begin
                        frame_len[15:8] <= data;
                        write_index <= 0;
                        if (full_len > 512) begin
                            state <= SYNC_A;
                            bad_frame <= 1;
                        end else state <= full_len == 0 ? CRC_LO : PAYLOAD;
                    end
                    PAYLOAD: begin
                        if (data < 8'h20 || data > 8'h7E) ascii_only <= 0;
                        if ({7'b0, write_index} == frame_len - 16'd1) state <= CRC_LO;
                        else write_index <= write_index + 1'b1;
                    end
                    CRC_LO: begin crc_lo <= data; state <= CRC_HI; end
                    CRC_HI: begin
                        frame_valid <= {data, crc_lo} == crc;
                        bad_frame <= {data, crc_lo} != crc;
                        state <= SYNC_A;
                    end
                    default: state <= SYNC_A;
                endcase
            end else if (state != SYNC_A) begin
                if (gap == TIMEOUT_LAST) state <= SYNC_A;
                else gap <= gap + 1'b1;
            end
        end
    end
endmodule

module vb_frame_tx (
    input  wire        clk, rst,
    input  wire        frame_valid,
    output wire        frame_ready,
    input  wire [7:0]  frame_type, frame_turn,
    input  wire [15:0] frame_seq,
    input  wire [9:0]  frame_len,
    output reg  [8:0]  payload_index,
    input  wire [7:0]  payload_data,
    output wire        payload_take,
    output reg  [7:0]  data,
    output wire        byte_valid,
    input  wire        byte_ready
);
    localparam [3:0] IDLE = 0, SYNC_A = 1, SYNC_B = 2, TYPE = 3, TURN = 4,
                     SEQ_LO = 5, SEQ_HI = 6, LEN_LO = 7, LEN_HI = 8, PAYLOAD = 9,
                     CRC_LO = 10, CRC_HI = 11;
    reg [3:0] state;
    reg [7:0] kind, turn;
    reg [15:0] seq, crc;
    reg [9:0] length;
    wire [15:0] next_crc;
    vb_crc16_byte crc_step (crc, data, next_crc);

    assign frame_ready = state == IDLE && byte_ready;
    assign byte_valid = state != IDLE;
    assign payload_take = state == PAYLOAD && byte_ready;

    always @* begin
        case (state)
            SYNC_A: data = 8'hA5;
            SYNC_B: data = 8'h5A;
            TYPE: data = kind;
            TURN: data = turn;
            SEQ_LO: data = seq[7:0];
            SEQ_HI: data = seq[15:8];
            LEN_LO: data = length[7:0];
            LEN_HI: data = {6'b0, length[9:8]};
            PAYLOAD: data = payload_data;
            CRC_LO: data = crc[7:0];
            CRC_HI: data = crc[15:8];
            default: data = 0;
        endcase
    end

    always @(posedge clk) begin
        if (rst) begin
            state <= IDLE;
            payload_index <= 0;
            kind <= 0;
            turn <= 0;
            seq <= 0;
            length <= 0;
            crc <= 16'hFFFF;
        end else if (frame_ready && frame_valid) begin
            state <= SYNC_A;
            payload_index <= 0;
            kind <= frame_type;
            turn <= frame_turn;
            seq <= frame_seq;
            length <= frame_len;
            crc <= 16'hFFFF;
        end else if (byte_valid && byte_ready) begin
            if (state >= TYPE && state <= PAYLOAD) crc <= next_crc;
            case (state)
                LEN_HI: state <= length == 0 ? CRC_LO : PAYLOAD;
                PAYLOAD: begin
                    if ({1'b0, payload_index} == length - 10'd1) state <= CRC_LO;
                    else payload_index <= payload_index + 1'b1;
                end
                CRC_HI: state <= IDLE;
                default: state <= state + 1'b1;
            endcase
        end
    end
endmodule
