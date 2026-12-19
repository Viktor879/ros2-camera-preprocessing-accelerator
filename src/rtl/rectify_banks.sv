// Each independent array is at most 32K deep. This keeps the 7-series
// implementation out of the 64K x 1 dedicated RAMB36E1 cascade mode.
(* keep_hierarchy = "yes" *)
module pixel_segment #(parameter integer AW = 15) (
    input wire clk, we, re,
    input wire [AW-1:0] addr,
    input wire [7:0] data,
    output reg [7:0] q
);
    (* ram_style = "block" *) reg [7:0] mem [0:(1<<AW)-1];
    always @(posedge clk) begin
        if (we) mem[addr]<=data;
        if (re) q<=mem[addr];
    end
endmodule

// Four parity banks, exactly one copy of the resized image. Per bank,
// 32768 + 16384 + 8192 + 256 = 57600 byte addresses (0 through 0xe0ff).
// The selector advances on the same read edge as the synchronous RAM.
// It stays fixed across stalls and writes, preserving the one-cycle read.
module pixel_bank (
    input wire clk, we, re,
    input wire [15:0] addr,
    input wire [7:0] data,
    output wire [7:0] q
);
    wire [1:0] page = !addr[15] ? 2'd0 : !addr[14] ? 2'd1 :
                      !addr[13] ? 2'd2 : 2'd3;
    wire [7:0] q0,q1,q2,q3;
    reg [1:0] read_page;
    always @(posedge clk) if (re) read_page <= page;
    pixel_segment #(.AW(15)) p0(clk,we && page==0,re && page==0,addr[14:0],data,q0);
    pixel_segment #(.AW(14)) p1(clk,we && page==1,re && page==1,addr[13:0],data,q1);
    pixel_segment #(.AW(13)) p2(clk,we && page==2,re && page==2,addr[12:0],data,q2);
    pixel_segment #(.AW(8))  p3(clk,we && page==3,re && page==3,addr[7:0],data,q3);
    assign q = read_page==0 ? q0 : read_page==1 ? q1 : read_page==2 ? q2 : q3;
endmodule

module rectify_banks (
    input wire clk,rst_n,launch,
    input wire [10:0] rw,rh,
    input wire write_pixel,
    input wire [7:0] pixel,
    input wire advance, map_valid,
    input wire [31:0] map_word,
    output wire valid,
    output wire [31:0] pixels,
    output wire [4:0] fx,fy
);
    // The fixed stride of 320 cells removes a runtime stride multiply.
    function automatic [15:0] stride(input [8:0] row);
        stride=({7'b0,row}<<8)+({7'b0,row}<<6);
    endfunction
    reg [9:0] wx;
    reg [8:0] wy;
    wire [1:0] bank={wy[0],wx[0]};
    wire [15:0] waddr=stride({1'b0,wy[8:1]})+{7'b0,wx[9:1]};
    always @(posedge clk) begin
        if (!rst_n || launch) begin wx<=0; wy<=0; end
        else if (write_pixel) begin
            if (wx==rw[9:0]-1) begin wx<=0; wy<=wy+1; end
            else wx<=wx+1;
        end
    end

    function automatic [14:0] clamp(input [15:0] raw, input [9:0] extent);
        reg [14:0] bound;
        begin
            bound={extent-10'd1,5'b0};
            clamp=raw[15] ? 15'd0 : raw[14:0]>bound ? bound : raw[14:0];
        end
    endfunction
    reg [14:0] u,v;
    wire [9:0] x=u[14:5], y=v[14:5];
    wire edge_x=x==rw[9:0]-1, edge_y=y==rh[9:0]-1;
    wire [15:0] base=stride(y[9:1])+{7'b0,x[9:1]};
    // Odd origin: the even neighbor is in the next cell. At the border, duplicate.
    wire [15:0] dx=(x[0] && !edge_x) ? 16'd1 : 16'd0;
    wire [15:0] dy=(y[0] && !edge_y) ? 16'd320 : 16'd0;
    reg [15:0] addr0,addr1,addr2,addr3;
    reg [13:0] meta1,meta2;
    reg [2:0] en;
    always @(posedge clk) begin
        if (!rst_n || launch) en<=0;
        else if (advance) en<={en[1:0],map_valid};
        if (advance) begin
            u<=clamp(map_word[15:0],rw[9:0]);
            v<=clamp(map_word[31:16],rh[9:0]);
            addr0<=base+dx+dy;
            addr1<=base+dy;
            addr2<=base+dx;
            addr3<=base;
            meta1<={edge_y,edge_x,y[0],x[0],v[4:0],u[4:0]};
            meta2<=meta1;
        end
    end
    wire ren=advance && en[1];
    wire [7:0] ee,eo,oe,oo;
    pixel_bank b00(clk,write_pixel && bank==0,ren,write_pixel?waddr:addr0,pixel,ee);
    pixel_bank b01(clk,write_pixel && bank==1,ren,write_pixel?waddr:addr1,pixel,eo);
    pixel_bank b10(clk,write_pixel && bank==2,ren,write_pixel?waddr:addr2,pixel,oe);
    pixel_bank b11(clk,write_pixel && bank==3,ren,write_pixel?waddr:addr3,pixel,oo);
    wire px=meta2[10], py=meta2[11];
    wire rx=meta2[12] ? px : !px;
    wire ry=meta2[13] ? py : !py;
    wire [7:0] le=px?eo:ee, lo=px?oo:oe;
    wire [7:0] re=rx?eo:ee, ro=rx?oo:oe;
    assign pixels={ry?ro:re, ry?lo:le, py?ro:re, py?lo:le};
    assign valid=en[2];
    assign fx=meta2[4:0];
    assign fy=meta2[9:5];
endmodule
