`timescale 1ns / 1ps
`default_nettype none

// HW-PersianNorm v1 code-point mapper.
//
// One combinational rule table, matching python/hw_profile.py exactly:
//   * U+FFFD is a separator.
//   * Arabic diacritics and tatweel are deleted without splitting a token.
//   * Arabic yeh/kaf and hamza forms are unified.
//   * Arabic-Indic and Persian digits become ASCII digits.
//   * Persian/Arabic/Latin letters, ASCII digits, ZWNJ and hyphen are emitted.
//   * Everything else is a separator.

module persian_mapper (
    input  wire logic [31:0] cp,
    output logic      [1:0]  kind,
    output logic      [31:0] mapped_cp
);

    localparam logic [1:0] KIND_EMIT   = 2'd0;
    localparam logic [1:0] KIND_DELETE = 2'd1;
    localparam logic [1:0] KIND_SEP    = 2'd2;

    always_comb begin
        kind      = KIND_SEP;
        mapped_cp = cp;

        if (cp == 32'h0000_FFFD) begin
            kind = KIND_SEP;

        end else if (
            ((cp >= 32'h0000_0610) && (cp <= 32'h0000_061A)) ||
            ((cp >= 32'h0000_064B) && (cp <= 32'h0000_065F)) ||
            (cp == 32'h0000_0670) ||
            ((cp >= 32'h0000_06D6) && (cp <= 32'h0000_06ED)) ||
            (cp == 32'h0000_0640)
        ) begin
            kind = KIND_DELETE;

        end else if ((cp == 32'h0000_064A) || (cp == 32'h0000_0649)) begin
            kind      = KIND_EMIT;
            mapped_cp = 32'h0000_06CC;  // Arabic yeh / alef maksura -> Farsi yeh

        end else if (cp == 32'h0000_0643) begin
            kind      = KIND_EMIT;
            mapped_cp = 32'h0000_06A9;  // Arabic kaf -> keheh

        end else if (cp == 32'h0000_0629) begin
            kind      = KIND_EMIT;
            mapped_cp = 32'h0000_0647;  // teh marbuta -> heh

        end else if (
            (cp == 32'h0000_0623) || (cp == 32'h0000_0625) ||
            (cp == 32'h0000_0671)
        ) begin
            kind      = KIND_EMIT;
            mapped_cp = 32'h0000_0627;  // hamza forms / alef wasla -> alef

        end else if ((cp >= 32'h0000_0660) && (cp <= 32'h0000_0669)) begin
            kind      = KIND_EMIT;
            mapped_cp = 32'h0000_0030 + (cp - 32'h0000_0660);

        end else if ((cp >= 32'h0000_06F0) && (cp <= 32'h0000_06F9)) begin
            kind      = KIND_EMIT;
            mapped_cp = 32'h0000_0030 + (cp - 32'h0000_06F0);

        end else if (
            (((cp >= 32'h0000_0620) && (cp <= 32'h0000_064A)) && (cp != 32'h0000_0640)) ||
            ((cp >= 32'h0000_066E) && (cp <= 32'h0000_06D3)) ||
            ((cp >= 32'h0000_06FA) && (cp <= 32'h0000_06FF)) ||
            ((cp >= 32'h0000_0750) && (cp <= 32'h0000_077F)) ||
            ((cp >= 32'h0000_08A0) && (cp <= 32'h0000_08FF)) ||
            ((cp >= 32'h0000_0041) && (cp <= 32'h0000_005A)) ||
            ((cp >= 32'h0000_0061) && (cp <= 32'h0000_007A)) ||
            ((cp >= 32'h0000_0030) && (cp <= 32'h0000_0039)) ||
            (cp == 32'h0000_200C) ||
            (cp == 32'h0000_002D)
        ) begin
            kind = KIND_EMIT;

        end
    end

endmodule

`default_nettype wire
