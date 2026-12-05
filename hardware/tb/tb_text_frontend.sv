`timescale 1ns / 1ps
`default_nettype none

// Differential testbench for the full text front-end (decoder + mapper +
// tokenizer + PHT-64 hasher) against the golden model token vectors.
//
// The runner (run_frontend_tests.ps1) copies one vector into the fixed files
//
//     data/vectors/current.bytes.hex
//     data/vectors/current.tokens.hex
//     data/vectors/current.sizes       (nbytes ncodepoints ntokens)
//
// and then runs the elaborated snapshot.  A PASS line is printed only when
// every token hash, length and is_number flag matches, in stream order.

module tb_text_frontend;

    localparam integer MAX_BYTES  = 1 << 20;
    localparam integer MAX_TOKENS = 1 << 18;
    localparam integer MAX_WAIT   = 5_000_000;

    logic clk = 1'b0;
`ifdef GL
    // Match the 13 ns sign-off constraint so SAIF activity is consistent with
    // the post-route clock.
    always #6.5 clk = ~clk;
`else
    always #5 clk = ~clk;
`endif

    logic        rst;
    logic        in_valid;
    logic [7:0]  in_byte;
    logic        in_ready;
    logic        out_valid;
    logic [63:0] out_hash;
    logic [15:0] out_len;
    logic        out_is_number;
    logic        out_ready;
    logic        eof;
    logic        done;

    logic [7:0]  bytes_mem  [0:MAX_BYTES-1];
    logic [63:0] exp_hash   [0:MAX_TOKENS-1];
    logic [15:0] exp_len    [0:MAX_TOKENS-1];
    logic        exp_num    [0:MAX_TOKENS-1];

    integer nbytes;
    integer ncps;
    integer ntokens;
    integer got;
    integer errors;
    integer i;
    integer k;
    integer wait_cycles;
    integer cycles;
    integer sizes_fd;
    integer tokens_fd;
    integer scan;

    logic [63:0] scan_hash;
    logic [15:0] scan_len;
    integer      scan_num;

    bit finished;
    bit measure;

    text_frontend dut (
        .clk           (clk),
        .rst           (rst),
        .in_valid      (in_valid),
        .in_byte       (in_byte),
        .in_ready      (in_ready),
        .out_valid     (out_valid),
        .out_hash      (out_hash),
        .out_len       (out_len),
        .out_is_number (out_is_number),
        .out_ready     (out_ready),
        .eof           (eof),
        .done          (done)
    );

    // Measure active cycles from the first input byte to done.
    always @(posedge clk) begin
        if (measure) begin
            cycles = cycles + 1;
        end
    end

    // Collect and compare tokens.  out_ready is held high.
    always @(posedge clk) begin
        if (!rst && out_valid) begin
            if (got >= ntokens) begin
                $display("FAIL: extra token at index %0d (hash=0x%016x len=%0d num=%0d)",
                         got, out_hash, out_len, out_is_number);
                errors = errors + 1;
            end else if (
                (out_hash      !== exp_hash[got]) ||
                (out_len       !== exp_len[got])  ||
                (out_is_number !== exp_num[got])
            ) begin
                $display(
                    "FAIL: token[%0d] got hash=0x%016x len=%0d num=%0d | expected hash=0x%016x len=%0d num=%0d",
                    got, out_hash, out_len, out_is_number,
                    exp_hash[got], exp_len[got], exp_num[got]
                );
                errors = errors + 1;
            end
            got = got + 1;
        end
    end

    initial begin
        rst       = 1'b1;
        in_valid  = 1'b0;
        in_byte   = 8'd0;
        out_ready = 1'b1;
        eof       = 1'b0;
        got       = 0;
        errors    = 0;
        cycles    = 0;
        finished  = 1'b0;
        measure   = 1'b0;

        sizes_fd = $fopen("data/vectors/current.sizes", "r");
        if (sizes_fd == 0) begin
            $fatal(1, "cannot open data/vectors/current.sizes");
        end
        scan = $fscanf(sizes_fd, "%d %d %d", nbytes, ncps, ntokens);
        $fclose(sizes_fd);
        if (scan != 3 || nbytes < 0 || ncps < 0 || ntokens < 0) begin
            $fatal(1, "bad data/vectors/current.sizes");
        end
        if (nbytes > MAX_BYTES || ntokens > MAX_TOKENS) begin
            $fatal(1, "vector too large: %0d bytes, %0d tokens", nbytes, ntokens);
        end

        if (nbytes > 0) $readmemh("data/vectors/current.bytes.hex", bytes_mem);

        tokens_fd = $fopen("data/vectors/current.tokens.hex", "r");
        if (tokens_fd == 0) begin
            $fatal(1, "cannot open data/vectors/current.tokens.hex");
        end
        k = 0;
        while ($fscanf(tokens_fd, "%h %h %d", scan_hash, scan_len, scan_num) == 3) begin
            if (k >= MAX_TOKENS) begin
                $fatal(1, "too many expected tokens");
            end
            exp_hash[k] = scan_hash;
            exp_len[k]  = scan_len;
            exp_num[k]  = (scan_num != 0);
            k = k + 1;
        end
        $fclose(tokens_fd);
        if (k != ntokens) begin
            $fatal(1, "expected %0d token lines, read %0d", ntokens, k);
        end

        repeat (3) @(negedge clk);
        rst = 1'b0;

`ifdef GL
        // Gate-level simulations include glbl's 100 ns GSR pulse.  Wait for
        // it to deassert before feeding the first byte.
        wait (glbl.GSR == 1'b0);
`endif

        cycles  = 0;
        measure = 1'b1;

        for (i = 0; i < nbytes; i = i + 1) begin
            @(negedge clk);
            in_valid = 1'b1;
            in_byte  = bytes_mem[i];
            #1;
            wait_cycles = 0;
            while (!in_ready) begin
                @(negedge clk);
                #1;
                wait_cycles = wait_cycles + 1;
                if (wait_cycles > 1000) begin
                    $fatal(1, "stuck waiting for in_ready at byte %0d", i);
                end
            end
            @(posedge clk);
        end

        @(negedge clk);
        in_valid = 1'b0;
        eof      = 1'b1;

        wait_cycles = 0;
        while (!done) begin
            @(posedge clk);
            wait_cycles = wait_cycles + 1;
            if (wait_cycles > MAX_WAIT) begin
                $fatal(1, "timeout waiting for done");
            end
        end

        measure = 1'b0;
        repeat (3) @(posedge clk);

        if (got != ntokens) begin
            $display("FAIL: emitted %0d tokens, expected %0d", got, ntokens);
            errors = errors + 1;
        end

        $display("STATS bytes=%0d tokens=%0d cycles=%0d", nbytes, ntokens, cycles);
        finished = 1'b1;
        if (errors == 0) begin
            $display("PASS bytes=%0d tokens=%0d", nbytes, ntokens);
            $finish;
        end else begin
            $fatal(1, "FAIL errors=%0d", errors);
        end
    end

    initial begin
        #(MAX_WAIT * 10);
        if (!finished) begin
            $fatal(1, "watchdog timeout");
        end
    end

endmodule

`default_nettype wire
