`timescale 1ns / 1ps
`default_nettype none

// Streaming Persian tokenizer + PHT-64 hasher.
//
// Consumes one mapper event per cycle and emits one token when a separator
// arrives or when the front-end requests a final flush at end of input.
//
// Token fields match python/hw_profile.py:
//   * hash      FNV-1a over the mapped code points (PHT-64)
//   * length    mapped code-point count, saturated at 0xffff
//   * is_number true only when every mapped code point is an ASCII digit
//
// A token is emitted only when it contains at least one character other than
// ZWNJ or hyphen; pure punctuation is therefore never emitted.

module persian_tokenizer (
    input  wire logic        clk,
    input  wire logic        rst,
    input  wire logic        cp_valid,
    input  wire logic [31:0] cp,
    output logic             cp_ready,
    output logic             out_valid,
    output logic [63:0]      out_hash,
    output logic [15:0]      out_len,
    output logic             out_is_number,
    input  wire logic        out_ready,
    input  wire logic        flush,
    output logic             done
);

    localparam logic [1:0] KIND_EMIT   = 2'd0;
    localparam logic [1:0] KIND_DELETE = 2'd1;
    localparam logic [1:0] KIND_SEP    = 2'd2;

    localparam logic [63:0] FNV_OFFSET = 64'hCBF2_9CE4_8422_2325;
    // FNV_PRIME = 0x0000_0100_0000_01B3 = 2^40 + 0x1B3.
    // Using the shift decomposition below avoids a general 64x64 multiplier,
    // which was the critical path in the first synthesis run.

    logic [1:0]  map_kind;
    logic [31:0] mapped_cp;

    persian_mapper u_mapper (
        .cp        (cp),
        .kind      (map_kind),
        .mapped_cp (mapped_cp)
    );

    logic [63:0] hash_r;
    logic [15:0] length_r;
    logic        is_number_r;
    logic        has_alnum_r;

    logic        out_valid_r;
    logic [63:0] out_hash_r;
    logic [15:0] out_len_r;
    logic        out_num_r;

    assign out_valid     = out_valid_r;
    assign out_hash      = out_hash_r;
    assign out_len       = out_len_r;
    assign out_is_number = out_num_r;

    wire out_slot = !out_valid_r || out_ready;
    assign cp_ready = out_slot;

    wire take_cp = cp_valid && cp_ready;
    wire is_digit = (mapped_cp >= 32'h0000_0030) && (mapped_cp <= 32'h0000_0039);
    wire is_non_alnum = (mapped_cp == 32'h0000_200C) || (mapped_cp == 32'h0000_002D);

    function automatic logic [63:0] fnv_step(
        input logic [63:0] h,
        input logic [31:0] value
    );
        logic [63:0] y;
        begin
            y = h ^ {32'd0, value};
            // y * (2^40 + 0x1B3) = y<<40 + y*(256+128+32+16+2+1)
            fnv_step = (y << 40) + (y << 8) + (y << 7) + (y << 5)
                     + (y << 4) + (y << 1) + y;
        end
    endfunction

    assign done = (length_r == 16'd0) && !out_valid_r && !cp_valid;

    always_ff @(posedge clk) begin
        if (rst) begin
            hash_r      <= FNV_OFFSET;
            length_r    <= 16'd0;
            is_number_r <= 1'b1;
            has_alnum_r <= 1'b0;
            out_valid_r <= 1'b0;
            out_hash_r  <= 64'd0;
            out_len_r   <= 16'd0;
            out_num_r   <= 1'b0;
        end else begin
            // Retire a consumed token by default.
            if (out_valid_r && out_ready) begin
                out_valid_r <= 1'b0;
            end

            if (take_cp) begin
                if (map_kind == KIND_EMIT) begin
                    hash_r <= fnv_step(hash_r, mapped_cp);
                    if (length_r != 16'hFFFF) begin
                        length_r <= length_r + 16'd1;
                    end
                    if (!is_digit) begin
                        is_number_r <= 1'b0;
                    end
                    if (!is_non_alnum) begin
                        has_alnum_r <= 1'b1;
                    end

                end else if (map_kind == KIND_SEP) begin
                    if (has_alnum_r) begin
                        out_valid_r <= 1'b1;
                        out_hash_r  <= hash_r;
                        out_len_r   <= length_r;
                        out_num_r   <= is_number_r;
                    end
                    // A separator always ends the token, even when the token
                    // contained only ZWNJ/hyphen and is therefore dropped.
                    hash_r      <= FNV_OFFSET;
                    length_r    <= 16'd0;
                    is_number_r <= 1'b1;
                    has_alnum_r <= 1'b0;
                end
                // KIND_DELETE: drop the character without ending the token.

            end else if (flush && out_slot) begin
                if (has_alnum_r) begin
                    out_valid_r <= 1'b1;
                    out_hash_r  <= hash_r;
                    out_len_r   <= length_r;
                    out_num_r   <= is_number_r;
                end
                hash_r      <= FNV_OFFSET;
                length_r    <= 16'd0;
                is_number_r <= 1'b1;
                has_alnum_r <= 1'b0;
            end
        end
    end

endmodule

`default_nettype wire
