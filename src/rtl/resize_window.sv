// Word serializer, schedule RAMs, read-before-write line delay and horizontal taps.
module resize_window (
    input wire clk,rst_n,prepare,launch,active,advance,
    input wire [10:0] iw,ih,rw,rh,
    output wire prepared,
    input wire [31:0] word_data,
    input wire word_valid,
    output wire word_ready,
    output reg scanned,
    output wire valid,
    output wire [31:0] pixels,
    output wire [4:0] fx,fy
);
    reg [31:0] word_q;
    reg [1:0] lane;
    reg have_word;
    reg [10:0] x,y;
    wire shift=active && advance && have_word;
    assign word_ready=active && (!have_word || (lane==3 && advance));
    wire [7:0] pix=word_q[7:0];
    wire [5:0] tx,ty;
    wire ready_x,ready_y;
    axis_marks #(.AW(11),.DEPTH(1280)) mx(
        clk,rst_n,prepare,iw,rw,ready_x,shift,x,tx);
    axis_marks #(.AW(10),.DEPTH(720)) my(
        clk,rst_n,prepare,ih,rh,ready_y,shift,y[9:0],ty);
    assign prepared=ready_x && ready_y;

    reg [7:0] line [0:1279];
    reg [7:0] tr,br,tl,bl;
    reg window_v;
    always @(posedge clk) if (shift) begin
        tr<=line[x];
        line[x]<=pix;
        br<=pix;
        tl<=tr;
        bl<=br;
    end
    // x=0 and y=0 have invalid marks. No uninitialized line value is sampled.
    always @(posedge clk) begin
        if (!rst_n || launch) begin
            x<=0; y<=0; lane<=0; have_word<=0; window_v<=0; scanned<=0;
        end else begin
            if (advance) window_v<=shift;
            if (shift) begin
                lane<=lane+1;
                word_q<={8'b0,word_q[31:8]};
                if (lane==3) have_word<=0;
                if (x==iw-1) begin
                    x<=0;
                    if (y==ih-1) scanned<=1;
                    else y<=y+1;
                end else x<=x+1;
            end
            if (word_valid && word_ready) begin
                have_word<=1;
                word_q<=word_data;
            end
        end
    end
    assign valid=window_v && tx[5] && ty[5];
    assign pixels={br,bl,tr,tl};
    assign fx=tx[4:0];
    assign fy=ty[4:0];
endmodule
