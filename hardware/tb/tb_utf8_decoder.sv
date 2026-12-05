`timescale 1ns / 1ps
`default_nettype none

// Differential testbench for rtl/utf8_decoder.sv against the golden model.
//
// The runner (run_decoder_tests.ps1) copies one vector into the fixed files
//
//     data/vectors/current.bytes.hex
//     data/vectors/current.codepoints.hex
//     data/vectors/current.sizes
//
// and then runs the already-elaborated snapshot.  A PASS line is printed only
// when the code-point count and every value match.

module tb_utf8_decoder;

    localparam integer MAX_BYTES = 1 << 20;
    localparam integer MAX_CPS   = 1 << 20;
    localparam integer MAX_WAIT  = 5_000_000;

    logic clk = 1'b0;
    always #5 clk = ~clk;

    logic        rst;
    logic        in_valid;
    logic [7:0]  in_byte;
    logic        in_ready;
    logic        out_valid;
    logic [31:0] out_cp;
    logic        out_ready;
    logic        eof;
    logic        done;

    logic [7:0]  bytes_mem [0:MAX_BYTES-1];
    logic [31:0] cp_mem    [0:MAX_CPS-1];

    integer nbytes;
    integer ncps;
    integer got;
    integer errors;
    integer i;
    integer wait_cycles;
    integer sizes_fd;
    integer scan;
    bit     finished;

    utf8_decoder dut (
        .clk       (clk),
        .rst       (rst),
        .in_valid  (in_valid),
        .in_byte   (in_byte),
        .in_ready  (in_ready),
        .out_valid (out_valid),
        .out_cp    (out_cp),
        .out_ready (out_ready),
        .eof       (eof),
        .done      (done)
    );

    // Collect outputs.  out_ready is held high, so one code point may appear
    // per cycle; sampling at posedge sees the value driven during the cycle.
    always @(posedge clk) begin
        if (!rst && out_valid) begin
            if (got >= ncps) begin
                $display("FAIL: extra code point 0x%08x at index %0d",
                         out_cp, got);
                errors = errors + 1;
            end else if (out_cp !== cp_mem[got]) begin
                $display("FAIL: cp[%0d] got=0x%08x expected=0x%08x",
                         got, out_cp, cp_mem[got]);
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
        finished  = 1'b0;

        sizes_fd = $fopen("data/vectors/current.sizes", "r");
        if (sizes_fd == 0) begin
            $fatal(1, "cannot open data/vectors/current.sizes");
        end
        scan = $fscanf(sizes_fd, "%d %d", nbytes, ncps);
        $fclose(sizes_fd);
        if (scan != 2 || nbytes < 0 || ncps < 0) begin
            $fatal(1, "bad data/vectors/current.sizes");
        end
        if (nbytes > MAX_BYTES || ncps > MAX_CPS) begin
            $fatal(1, "vector too large: %0d bytes, %0d code points",
                   nbytes, ncps);
        end

        if (nbytes > 0) $readmemh("data/vectors/current.bytes.hex", bytes_mem);
        if (ncps > 0)   $readmemh("data/vectors/current.codepoints.hex", cp_mem);

        repeat (3) @(negedge clk);
        rst = 1'b0;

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

        // Allow the output monitor to retire the last sampled code point.
        repeat (3) @(posedge clk);

        if (got != ncps) begin
            $display("FAIL: decoded %0d code points, expected %0d", got, ncps);
            errors = errors + 1;
        end

        finished = 1'b1;
        if (errors == 0) begin
            $display("PASS bytes=%0d codepoints=%0d", nbytes, ncps);
            $finish;
        end else begin
            $fatal(1, "FAIL errors=%0d", errors);
        end
    end

    // Absolute watchdog in case the handshake or the drive loop hangs.
    initial begin
        #(MAX_WAIT * 10);
        if (!finished) begin
            $fatal(1, "watchdog timeout");
        end
    end

endmodule

`default_nettype wire
