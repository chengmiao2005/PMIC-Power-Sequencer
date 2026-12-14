`timescale 1ns/1ps
`default_nettype none

// All inputs, including the two power-good flags, are synchronous to clk.
module pmic_sequencer #(
    parameter integer GOOD_CYCLES    = 3,
    parameter integer BAD_CYCLES     = 2,
    parameter integer TIMEOUT_CYCLES = 8
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       enable,
    input  wire       pg_a,
    input  wire       pg_b,
    output wire       en_a,
    output wire       en_b,
    output wire       ready,
    output reg  [2:0] fault_code
);

`ifndef SYNTHESIS
    initial begin
        if (GOOD_CYCLES < 1 || BAD_CYCLES < 1 || TIMEOUT_CYCLES < GOOD_CYCLES)
            $fatal(1, "Require 1 <= GOOD_CYCLES <= TIMEOUT_CYCLES and BAD_CYCLES >= 1");
    end
`endif

    // The low three state bits directly drive the registered outputs.
    localparam [3:0] OFF    = 4'b0000,
                     WAIT_A = 4'b0001,
                     WAIT_B = 4'b0011,
                     RUN    = 4'b0111,
                     FAULT  = 4'b1000;
    reg [3:0] state;
    assign {ready, en_b, en_a} = state[2:0];

    localparam [2:0] NONE      = 3'd0,
                     A_TIMEOUT = 3'd1,
                     B_TIMEOUT = 3'd2,
                     A_LOST    = 3'd3,
                     B_LOST    = 3'd4;

    // Counters hold *previous* samples; the current sample completes a run.
    localparam integer GW = (GOOD_CYCLES    > 1) ? $clog2(GOOD_CYCLES)    : 1;
    localparam integer BW = (BAD_CYCLES     > 1) ? $clog2(BAD_CYCLES)     : 1;
    localparam integer TW = (TIMEOUT_CYCLES > 1) ? $clog2(TIMEOUT_CYCLES) : 1;
    reg [GW-1:0] good_count;
    reg [BW-1:0] bad_a_count, bad_b_count;
    reg [TW-1:0] elapsed;

    wire waiting   = (state == WAIT_A) || (state == WAIT_B);
    wire watch_a   = (state == WAIT_B) || (state == RUN);
    wire watch_b   = (state == RUN);
    wire pg_target = (state == WAIT_A) ? pg_a : pg_b;
    wire qualified = pg_target && (good_count == GW'(GOOD_CYCLES - 1));
    wire last_tick = (elapsed == TW'(TIMEOUT_CYCLES - 1));
    wire lost_a    = watch_a && !pg_a && (bad_a_count == BW'(BAD_CYCLES - 1));
    wire lost_b    = watch_b && !pg_b && (bad_b_count == BW'(BAD_CYCLES - 1));

    // A loss wins simultaneous events. A valid final sample beats timeout.
    wire [2:0] trip = lost_a ? A_LOST :
                      lost_b ? B_LOST :
                      (waiting && last_tick && !qualified) ?
                          ((state == WAIT_A) ? A_TIMEOUT : B_TIMEOUT) : NONE;

    always @(posedge clk) begin
        if (!rst_n || !enable) begin
            state      <= OFF;
            fault_code <= NONE;
        end else if (trip != NONE) begin
            state      <= FAULT;
            fault_code <= trip;
        end else begin
            case (state)
                OFF:    state <= WAIT_A;
                WAIT_A: if (qualified) state <= WAIT_B;
                WAIT_B: if (qualified) state <= RUN;
                RUN:    state <= RUN;
                FAULT:  state <= FAULT;  // Hold the first fault until rearmed.
                default: state <= OFF;
            endcase
        end
    end

    always @(posedge clk) begin
        if (!rst_n || !enable || (trip != NONE)) begin
            elapsed     <= '0;
            good_count  <= '0;
            bad_a_count <= '0;
            bad_b_count <= '0;
        end else begin
            // Each rail's first sample is one edge after its enable rises.
            if (waiting && !qualified) begin
                elapsed    <= elapsed + 1'b1;
                good_count <= pg_target ? good_count + 1'b1 : '0;
            end else begin
                elapsed    <= '0;
                good_count <= '0;
            end

            // Keep A's low streak intact across the WAIT_B -> RUN boundary.
            bad_a_count <= (watch_a && !pg_a) ? bad_a_count + 1'b1 : '0;
            bad_b_count <= (watch_b && !pg_b) ? bad_b_count + 1'b1 : '0;
        end
    end
endmodule

`default_nettype wire
