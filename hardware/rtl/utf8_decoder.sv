`timescale 1ns / 1ps
`default_nettype none

// Streaming UTF-8 decoder for the HW-PersianNorm v1 profile.
//
// The decoder reproduces the exact best-effort policy of the golden model:
// an invalid or truncated sequence emits U+FFFD and advances by one byte.
// Bytes that were already consumed as continuations are replayed through a
// three-entry queue, so a sequence such as E0 80 80 becomes three U+FFFD
// code points, not one.
//
// Handshake:
//   * in_valid/in_byte/in_ready carry the UTF-8 byte stream.
//   * out_valid/out_cp/out_ready carry one 32-bit code point per event.
//   * eof marks the end of the byte stream.  Any pending partial sequence is
//     flushed as U+FFFD (followed by its replayed continuations), and done is
//     asserted when the decoder is completely idle.
//
// The module is simulation-oriented but written in synthesizable SystemVerilog
// (no dynamic allocation, no interfaces, no packages).

module utf8_decoder (
    input  wire logic        clk,
    input  wire logic        rst,
    input  wire logic        in_valid,
    input  wire logic [7:0]  in_byte,
    output logic             in_ready,
    output logic             out_valid,
    output logic [31:0]      out_cp,
    input  wire logic        out_ready,
    input  wire logic        eof,
    output logic             done
);

    localparam logic [31:0] CP_REPLACEMENT = 32'h0000_FFFD;

    // Partial-sequence state.  need == 0 means "waiting for a lead byte".
    logic [1:0]  need;
    logic [2:0]  seq_len;
    logic [31:0] acc;
    logic [7:0]  cont_buf [0:2];
    logic [1:0]  cont_count;

    // Replay queue for bytes that must be re-examined as lead bytes.
    logic [7:0] replay_buf [0:2];
    logic [1:0] replay_count;
    logic [1:0] replay_pos;

    logic        out_valid_r;
    logic [31:0] out_cp_r;

    assign out_valid = out_valid_r;
    assign out_cp    = out_cp_r;

    wire stall          = out_valid_r && !out_ready;
    wire replay_pending = (replay_count != 2'd0);
    wire is_cont        = (in_byte[7:6] == 2'b10);
    wire accept_ok      = (need == 2'd0) || is_cont || !in_valid;
    assign in_ready     = !stall && !replay_pending && accept_ok;

    wire process_replay = !stall && replay_pending;
    wire process_input  = !stall && !replay_pending && in_valid;
    wire flush          = !stall && !replay_pending && !in_valid && eof && (need != 2'd0);

    assign done = eof && (need == 2'd0) && !replay_pending &&
                  !out_valid_r && !in_valid && !stall;

    // Code point assembled by the current continuation byte, and whether it
    // satisfies the shortest-form / range checks of RFC 3629.
    logic [31:0] cp_next;
    logic        cp_ok;

    always_comb begin
        cp_next = (acc << 6) | {26'd0, in_byte[5:0]};
        cp_ok   = 1'b1;
        if (seq_len == 3'd3) begin
            if ((cp_next < 32'h0000_0800) ||
                ((cp_next >= 32'h0000_D800) && (cp_next <= 32'h0000_DFFF))) begin
                cp_ok = 1'b0;
            end
        end else if (seq_len == 3'd4) begin
            if ((cp_next < 32'h0001_0000) || (cp_next > 32'h0010_FFFF)) begin
                cp_ok = 1'b0;
            end
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            need         <= 2'd0;
            seq_len      <= 3'd0;
            acc          <= 32'd0;
            cont_count   <= 2'd0;
            replay_count <= 2'd0;
            replay_pos   <= 2'd0;
            out_valid_r  <= 1'b0;
            out_cp_r     <= 32'd0;
        end else if (!stall) begin
            // Default: retire the current output when the consumer takes it.
            if (out_valid_r && out_ready) begin
                out_valid_r <= 1'b0;
            end

            if (process_replay) begin
                // Replayed bytes are continuations (0x80..0xBF), which are
                // never valid lead bytes: emit U+FFFD and consume one.
                out_valid_r <= 1'b1;
                out_cp_r    <= CP_REPLACEMENT;
                if (replay_count == 2'd1) begin
                    replay_count <= 2'd0;
                    replay_pos   <= 2'd0;
                end else begin
                    replay_count <= replay_count - 2'd1;
                    replay_pos   <= replay_pos + 2'd1;
                end

            end else if (process_input && (need == 2'd0)) begin
                // Lead byte (or stray byte) in idle state.
                if (in_byte < 8'h80) begin
                    out_valid_r <= 1'b1;
                    out_cp_r    <= {24'd0, in_byte};

                end else if ((in_byte >= 8'hC2) && (in_byte <= 8'hDF)) begin
                    need       <= 2'd1;
                    seq_len    <= 3'd2;
                    acc        <= {26'd0, in_byte[4:0]};
                    cont_count <= 2'd0;

                end else if ((in_byte >= 8'hE0) && (in_byte <= 8'hEF)) begin
                    need       <= 2'd2;
                    seq_len    <= 3'd3;
                    acc        <= {28'd0, in_byte[3:0]};
                    cont_count <= 2'd0;

                end else if ((in_byte >= 8'hF0) && (in_byte <= 8'hF4)) begin
                    need       <= 2'd3;
                    seq_len    <= 3'd4;
                    acc        <= {29'd0, in_byte[2:0]};
                    cont_count <= 2'd0;

                end else begin
                    // 0x80..0xBF, 0xC0, 0xC1 and 0xF5..0xFF.
                    out_valid_r <= 1'b1;
                    out_cp_r    <= CP_REPLACEMENT;
                end

            end else if (process_input && (need != 2'd0)) begin
                if (is_cont) begin
                    if (need == 2'd1) begin
                        // Last continuation: complete the sequence.
                        if (cp_ok) begin
                            out_valid_r <= 1'b1;
                            out_cp_r    <= cp_next;
                            need        <= 2'd0;
                            cont_count  <= 2'd0;
                        end else begin
                            // Invalid code point: emit one replacement and
                            // replay this continuation plus the earlier ones.
                            out_valid_r <= 1'b1;
                            out_cp_r    <= CP_REPLACEMENT;
                            replay_buf[0] <= (cont_count == 2'd0) ? in_byte : cont_buf[0];
                            replay_buf[1] <= (cont_count <= 2'd1) ? in_byte : cont_buf[1];
                            replay_buf[2] <= in_byte;
                            replay_count  <= cont_count + 2'd1;
                            replay_pos    <= 2'd0;
                            need          <= 2'd0;
                            cont_count    <= 2'd0;
                        end
                    end else begin
                        // Intermediate continuation: accumulate and remember
                        // it in case the sequence later turns out to be bad.
                        acc               <= cp_next;
                        need              <= need - 2'd1;
                        cont_buf[cont_count] <= in_byte;
                        cont_count        <= cont_count + 2'd1;
                    end

                end else begin
                    // Non-continuation inside a sequence: emit U+FFFD, replay
                    // the continuations already consumed, and leave the
                    // current byte unconsumed for the next idle cycle.
                    out_valid_r <= 1'b1;
                    out_cp_r    <= CP_REPLACEMENT;
                    replay_buf[0] <= cont_buf[0];
                    replay_buf[1] <= cont_buf[1];
                    replay_buf[2] <= cont_buf[2];
                    replay_count  <= cont_count;
                    replay_pos    <= 2'd0;
                    need          <= 2'd0;
                    cont_count    <= 2'd0;
                end

            end else if (flush) begin
                // End of input inside a partial sequence: one replacement,
                // then replay the continuations already consumed.
                out_valid_r   <= 1'b1;
                out_cp_r      <= CP_REPLACEMENT;
                replay_buf[0] <= cont_buf[0];
                replay_buf[1] <= cont_buf[1];
                replay_buf[2] <= cont_buf[2];
                replay_count  <= cont_count;
                replay_pos    <= 2'd0;
                need          <= 2'd0;
                cont_count    <= 2'd0;
            end
        end
    end

endmodule

`default_nettype wire
