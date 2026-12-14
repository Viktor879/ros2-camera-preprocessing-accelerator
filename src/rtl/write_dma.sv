// Byte packer and 32-word elastic FIFO. AW and W can complete in either order.
// A whole burst is in the FIFO before either VALID is asserted.
module write_dma (
    input wire clk,rst_n,start,
    input wire [31:0] base,
    input wire [19:0] words,
    input wire [7:0] pixel,
    input wire valid,
    output wire ready,
    output reg [31:0] awaddr,
    output wire [7:0] awlen,
    output wire awvalid,
    input wire awready,
    output wire [31:0] wdata,
    output wire wvalid, wlast,
    input wire wready,
    input wire [1:0] bresp,
    input wire bvalid,
    output wire bready,
    output wire done,fault
);
    reg [31:0] fifo [0:31];
    reg [4:0] put,get;
    reg [5:0] used;
    reg [23:0] pack_q;
    reg [1:0] lane;
    reg [19:0] remaining;
    reg [4:0] left;
    reg pending, need_aw;
    wire [4:0] size=remaining>=16 ? 5'd16 : remaining[4:0];
    assign ready=(used!=32);
    wire push=valid && ready && lane==3;
    wire pop=wvalid && wready;
    assign awvalid=need_aw;
    assign awlen={3'b0,size}-8'd1;
    assign wvalid=left!=0;
    assign wdata=fifo[get];
    assign wlast=left==1;
    assign bready=pending && !need_aw && left==0;
    assign done=bready && bvalid && remaining<=16;
    assign fault=bready && bvalid && bresp!=0;

    always @(posedge clk) if (push) fifo[put]<={pixel,pack_q};

    always @(posedge clk) begin
        if (!rst_n || start) begin
            put<=0; get<=0; used<=0; lane<=0;
            left<=0; pending<=0; need_aw<=0;
            remaining<=rst_n ? words : 0;
            awaddr<=base;
        end else begin
            if (valid && ready) begin
                pack_q<={pixel,pack_q[23:8]};
                lane<=lane+1;
            end
            if (push) put<=put+1;
            if (pop) get<=get+1;
            case ({push,pop})
                2'b10: used<=used+1;
                2'b01: used<=used-1;
                default: used<=used;
            endcase
            if (!pending && remaining!=0 && used>={1'b0,size}) begin
                pending<=1;
                need_aw<=1;
                left<=size;
            end
            if (awvalid && awready) need_aw<=0;
            if (pop) left<=left-1;
            if (bready && bvalid) begin
                pending<=0;
                remaining<=remaining-{15'b0,size};
                awaddr<=awaddr+32'd64;
            end
        end
    end
endmodule
