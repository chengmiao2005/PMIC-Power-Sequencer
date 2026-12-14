`timescale 1ns/1ps
`default_nettype none

// Drive each input vector away from the active edge. Sample after NBA updates.
module tb #(
    parameter integer GOOD = 3,
    parameter integer BAD = 2,
    parameter integer LIMIT = 8
);
    reg clk = 0;
    reg rst_n, enable, pg_a, pg_b;
    wire en_a, en_b, ready;
    wire [2:0] fault_code;
    integer stim, results, count;
    reg [3:0] inputs;

    pmic_sequencer #(
        .GOOD_CYCLES(GOOD), .BAD_CYCLES(BAD), .TIMEOUT_CYCLES(LIMIT)
    ) dut (
        .clk(clk), .rst_n(rst_n), .enable(enable), .pg_a(pg_a), .pg_b(pg_b),
        .en_a(en_a), .en_b(en_b), .ready(ready), .fault_code(fault_code)
    );

    initial begin
        stim = $fopen("stim.txt", "r");
        results = $fopen("observed.txt", "w");
        if (!stim || !results) $fatal(1, "Cannot open simulation files");
        if ($test$plusargs("trace")) begin
            $dumpfile("trace.vcd");
            $dumpvars(0, dut);
        end
        count = 0;
        while ($fscanf(stim, "%b", inputs) == 1) begin
            {rst_n, enable, pg_a, pg_b} = inputs;
            #5 clk = 1;
            #1;
            if ((^{en_a, en_b, ready, fault_code}) === 1'bx)
                $fatal(1, "X or Z in output at edge %0d", count + 1);
            $fdisplay(results, "%b%b%b%d", en_a, en_b, ready, fault_code);
            count = count + 1;
            #4 clk = 0;
        end
        if (!$feof(stim) || count == 0) $fatal(1, "Invalid or empty stimulus");
        $fclose(stim);
        $fclose(results);
        $finish;
    end
endmodule

`default_nettype wire
