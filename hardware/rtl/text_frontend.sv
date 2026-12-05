`timescale 1ns / 1ps
`default_nettype none

// Full HW-PersianNorm v1 text front-end:
//
//     UTF-8 bytes -> decoder -> mapper -> tokenizer + PHT-64 hasher -> tokens
//
// Handshake mirrors the byte stream: in_valid/in_byte/in_ready on the input
// and out_valid/out_hash/out_len/out_is_number/out_ready on the output.
//
// eof must be asserted after the last byte.  The decoder flushes any partial
// UTF-8 sequence; once it is idle, the tokenizer emits the final token (if it
// contains at least one non-ZWNJ/hyphen character).  done is asserted only
// when both stages are idle and the last token has been consumed.

module text_frontend (
    input  wire logic        clk,
    input  wire logic        rst,
    input  wire logic        in_valid,
    input  wire logic [7:0]  in_byte,
    output logic             in_ready,
    output logic             out_valid,
    output logic [63:0]      out_hash,
    output logic [15:0]      out_len,
    output logic             out_is_number,
    input  wire logic        out_ready,
    input  wire logic        eof,
    output logic             done
);

    logic        dec_valid;
    logic [31:0] dec_cp;
    logic        dec_ready;
    logic        dec_done;
    logic        tok_done;

    utf8_decoder u_decoder (
        .clk       (clk),
        .rst       (rst),
        .in_valid  (in_valid),
        .in_byte   (in_byte),
        .in_ready  (in_ready),
        .out_valid (dec_valid),
        .out_cp    (dec_cp),
        .out_ready (dec_ready),
        .eof       (eof),
        .done      (dec_done)
    );

    persian_tokenizer u_tokenizer (
        .clk           (clk),
        .rst           (rst),
        .cp_valid      (dec_valid),
        .cp            (dec_cp),
        .cp_ready      (dec_ready),
        .out_valid     (out_valid),
        .out_hash      (out_hash),
        .out_len       (out_len),
        .out_is_number (out_is_number),
        .out_ready     (out_ready),
        .flush         (dec_done),
        .done          (tok_done)
    );

    assign done = dec_done && tok_done;

endmodule

`default_nettype wire
