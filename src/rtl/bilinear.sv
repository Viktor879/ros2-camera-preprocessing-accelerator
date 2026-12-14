// Common, stallable four-tap sampler. No rounding between horizontal and vertical.
// SPLIT_BLEND moves bank selection and four horizontal products to separate stages.
module bilinear #(parameter integer SPLIT_BLEND=1) (
    input wire clk,rst_n,advance,in_valid,
    input wire [31:0] pixels,
    input wire [4:0] fx,fy,
    output wire out_valid,
    output wire [7:0] pixel
);
    wire [31:0] p;
    wire [4:0] a,frac_y,delayed_y;
    wire [5:0] wx=6'd32-{1'b0,a};
    wire [12:0] prod0=p[7:0]*wx, prod1=p[15:8]*a;
    wire [12:0] prod2=p[23:16]*wx, prod3=p[31:24]*a;
    wire [12:0] t0,t1,t2,t3;
    wire valid_h;
    generate if (SPLIT_BLEND!=0) begin : split
        reg [31:0] q;
        reg [4:0] qx,qy,qb;
        reg [12:0] m0,m1,m2,m3;
        reg [1:0] ok;
        always @(posedge clk) begin
            if (!rst_n) ok<=0;
            else if (advance) ok<={ok[0],in_valid};
            if (advance) begin
                q<=pixels; qx<=fx; qy<=fy;
                m0<=prod0; m1<=prod1; m2<=prod2; m3<=prod3;
                qb<=frac_y;
            end
        end
        assign p=q;
        assign a=qx;
        assign frac_y=qy;
        assign delayed_y=qb;
        assign {t0,t1,t2,t3}={m0,m1,m2,m3};
        assign valid_h=ok[1];
    end else begin : compact
        assign p=pixels;
        assign a=fx;
        assign frac_y=fy;
        assign delayed_y=frac_y;
        assign {t0,t1,t2,t3}={prod0,prod1,prod2,prod3};
        assign valid_h=in_valid;
    end endgenerate
    reg [2:0] v;
    reg [12:0] top,bot;
    reg [4:0] b;
    reg [17:0] upper,lower,rounded;
    wire [5:0] wy=6'd32-{1'b0,b};
    always @(posedge clk) begin
        if (!rst_n) v<=0;
        else if (advance) v<={v[1:0],valid_h};
        if (advance) begin
            top<=t0+t1;
            bot<=t2+t3;
            b<=delayed_y;
            upper<=top*wy;
            lower<=bot*b;
            rounded<=upper+lower+18'd512;
        end
    end
    assign pixel=rounded[17:10];
    assign out_valid=v[2];
endmodule
