// Single-entry AXI4-Lite slave. AW and W are captured independently.
// The live configuration registers are write-locked for the whole job.
module control_regs (
    input wire clk,rst_n,
    input wire [7:0] awaddr,
    input wire awvalid,
    output wire awready,
    input wire [31:0] wdata,
    input wire [3:0] wstrb,
    input wire wvalid,
    output wire wready,
    output reg [1:0] bresp,
    output reg bvalid,
    input wire bready,
    input wire [7:0] araddr,
    input wire arvalid,
    output wire arready,
    output reg [31:0] rdata,
    output reg [1:0] rresp,
    output reg rvalid,
    input wire rready,
    input wire [1:0] phase,
    input wire done,error,
    input wire [31:0] cycles,resize_cycles,rectify_cycles,mid_count,out_count,stalls,
    output wire go,
    output reg [31:0] input_base,mid_base,map_base,output_base,
    output reg [31:0] in_size,mid_size,out_size
);
    reg ah,dh;
    reg [7:0] a;
    reg [31:0] d;
    reg [3:0] st;
    assign awready=!ah && !bvalid;
    assign wready=!dh && !bvalid;
    assign arready=!rvalid;
    wire idle=phase==0;
    assign go=ah && dh && a==0 && d[0] && st[0] && idle;

    function automatic [31:0] merge(input [31:0] oldval,input [31:0] newval,
                                    input [3:0] enables);
        integer k;
        begin
            for (k=0;k<4;k=k+1)
                merge[k*8+:8]=enables[k] ? newval[k*8+:8] : oldval[k*8+:8];
        end
    endfunction
    always @(posedge clk) begin
        if (!rst_n) begin
            ah<=0; dh<=0; bvalid<=0; rvalid<=0;
            input_base<=0; mid_base<=0; map_base<=0; output_base<=0;
            in_size<=0; mid_size<=0; out_size<=0;
        end else begin
            if (awready && awvalid) begin ah<=1; a<=awaddr; end
            if (wready && wvalid) begin dh<=1; d<=wdata; st<=wstrb; end
            if (bvalid && bready) bvalid<=0;
            if (ah && dh) begin
                ah<=0; dh<=0; bvalid<=1;
                bresp<=2'b00;
                if (!idle) bresp<=2'b10;
                else case (a)
                    8'h00: bresp<=0;
                    8'h10: input_base<=merge(input_base,d,st);
                    8'h14: mid_base<=merge(mid_base,d,st);
                    8'h18: map_base<=merge(map_base,d,st);
                    8'h1c: output_base<=merge(output_base,d,st);
                    8'h20: in_size<=merge(in_size,d,st);
                    8'h24: mid_size<=merge(mid_size,d,st);
                    8'h28: out_size<=merge(out_size,d,st);
                    default: bresp<=2'b10;
                endcase
            end
            if (rvalid && rready) rvalid<=0;
            if (arready && arvalid) begin
                rvalid<=1;
                rresp<=2'b00;
                case (araddr)
                    8'h00: rdata<={26'b0,phase,1'b0,error,done,idle};
                    8'h04: rdata<=32'h43414d31; // CAM1
                    8'h10: rdata<=input_base;
                    8'h14: rdata<=mid_base;
                    8'h18: rdata<=map_base;
                    8'h1c: rdata<=output_base;
                    8'h20: rdata<=in_size;
                    8'h24: rdata<=mid_size;
                    8'h28: rdata<=out_size;
                    8'h30: rdata<=cycles;
                    8'h34: rdata<=resize_cycles;
                    8'h38: rdata<=rectify_cycles;
                    8'h3c: rdata<=mid_count;
                    8'h40: rdata<=out_count;
                    8'h44: rdata<=stalls;
                    default: begin rdata<=0; rresp<=2'b10; end
                endcase
            end
        end
    end
endmodule
