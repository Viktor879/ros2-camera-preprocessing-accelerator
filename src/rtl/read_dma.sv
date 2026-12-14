// One outstanding INCR read, up to 16 32-bit beats. Bases are 64-byte aligned.
module read_dma (
    input wire clk,rst_n,start,
    input wire [31:0] base,
    input wire [19:0] words,
    output reg [31:0] araddr,
    output wire [7:0] arlen,
    output wire arvalid,
    input wire arready,
    input wire [31:0] rdata,
    input wire [1:0] rresp,
    input wire rvalid,rlast,
    output wire rready,
    output wire [31:0] data,
    output wire valid,
    input wire ready,
    output wire fault
);
    reg [19:0] remaining;
    reg [4:0] left;
    wire [4:0] size=remaining>=16 ? 5'd16 : remaining[4:0];
    assign arlen={3'b0,size}-8'd1;
    assign arvalid=(remaining!=0 && left==0);
    assign rready=(left!=0 && ready);
    assign valid=(left!=0 && rvalid);
    assign data=rdata;
    assign fault=rready && rvalid && (rresp!=0 || (rlast!=(left==1)));
    always @(posedge clk) begin
        if (!rst_n) begin remaining<=0; left<=0; araddr<=0; end
        else if (start) begin
            remaining<=words;
            araddr<=base;
            left<=0;
        end else if (arvalid && arready) begin
            remaining<=remaining-{15'b0,size};
            araddr<=araddr+32'd64;
            left<=size;
        end else if (rvalid && rready) left<=left-1;
    end
endmodule
