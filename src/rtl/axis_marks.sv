// Per-axis schedule. A valid tag at i uses the pair [i-1,i].
// dist is the distance to the next output, in units of 1/dst pixels.
module axis_marks #(
    parameter AW=11, parameter DEPTH=1280
) (
    input wire clk, rst_n, start,
    input wire [10:0] src, dst,
    output reg ready,
    input wire advance,
    input wire [AW-1:0] pos,
    output reg [5:0] tag
);
    localparam [1:0] IDLE=0, FIRST=1, STEP=2, DIV=3;
    reg [1:0] state;
    reg [10:0] i, dist_q, rem_q;
    reg [4:0] frac;
    reg [2:0] bits_left;
    wire [11:0] twice={rem_q,1'b0};
    wire ge=twice>={1'b0,dst};
    wire [11:0] residue=ge ? twice-{1'b0,dst} : twice;
    wire [4:0] next_frac={frac[3:0],ge};
    wire skip=state==STEP && dist_q>=dst;
    wire emit_mark=state==DIV && bits_left==1;
    wire wr=state==FIRST || skip || emit_mark;
    reg [5:0] mem [0:DEPTH-1];

    always @(posedge clk) begin
        if (wr) mem[i[AW-1:0]] <= emit_mark ? {1'b1,next_frac} : 6'd0;
        if (advance) tag<=mem[pos];
    end

    always @(posedge clk) begin
        if (!rst_n) begin
            state<=IDLE;
            ready<=0;
            i<=0;
        end else if (start) begin
            ready<=0;
            state<=FIRST;
            i<=0;
            dist_q<=0;
        end else case (state)
            FIRST: begin i<=1; state<=STEP; end
            STEP: if (skip) begin
                dist_q<=dist_q-dst;
                if (i==src-1) begin ready<=1; state<=IDLE; end
                else i<=i+1;
            end else begin
                rem_q<=dist_q;
                // Result is below src, so the 11-bit modular sum is exact.
                dist_q<=dist_q+(src-dst);
                frac<=0;
                bits_left<=5;
                state<=DIV;
            end
            DIV: begin
                rem_q<=residue[10:0];
                frac<=next_frac;
                bits_left<=bits_left-1;
                if (emit_mark) begin
                    if (i==src-1) begin ready<=1; state<=IDLE; end
                    else begin i<=i+1; state<=STEP; end
                end
            end
            default: state<=IDLE;
        endcase
    end
endmodule
