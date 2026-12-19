// CAM1. One clock, synchronous active-low reset. All addresses are byte addresses.
// The AXI4 manager uses one ID (constant 0), normal, non-exclusive INCR transfers.
module camera_top #(parameter integer SPLIT_BLEND=1) (
    input wire clk, rst_n,
    input wire [7:0] s_axi_awaddr,
    input wire s_axi_awvalid, output wire s_axi_awready,
    input wire [31:0] s_axi_wdata, input wire [3:0] s_axi_wstrb,
    input wire s_axi_wvalid, output wire s_axi_wready,
    output wire [1:0] s_axi_bresp, output wire s_axi_bvalid, input wire s_axi_bready,
    input wire [7:0] s_axi_araddr,
    input wire s_axi_arvalid, output wire s_axi_arready,
    output wire [31:0] s_axi_rdata, output wire [1:0] s_axi_rresp,
    output wire s_axi_rvalid, input wire s_axi_rready,

    output wire [31:0] m_axi_araddr, output wire [7:0] m_axi_arlen,
    output wire [2:0] m_axi_arsize, output wire [1:0] m_axi_arburst,
    output wire m_axi_arvalid, input wire m_axi_arready,
    input wire [31:0] m_axi_rdata, input wire [1:0] m_axi_rresp,
    input wire m_axi_rlast, m_axi_rvalid, output wire m_axi_rready,
    output wire [31:0] m_axi_awaddr, output wire [7:0] m_axi_awlen,
    output wire [2:0] m_axi_awsize, output wire [1:0] m_axi_awburst,
    output wire m_axi_awvalid, input wire m_axi_awready,
    output wire [31:0] m_axi_wdata, output wire [3:0] m_axi_wstrb,
    output wire m_axi_wlast, m_axi_wvalid, input wire m_axi_wready,
    input wire [1:0] m_axi_bresp, input wire m_axi_bvalid, output wire m_axi_bready
);

    // Inputs launch at the upstream rising edge and settle before the
    // falling edge under the 0.2..1.0 ns contract at 100 MHz. Capture
    // them together here. The next rising edge still performs each AXI
    // transfer. Both half-cycle paths are timed, with no exceptions.
    reg sampled_rst_n;
    reg [7:0] sampled_s_axi_awaddr;
    reg sampled_s_axi_awvalid;
    reg [31:0] sampled_s_axi_wdata;
    reg [3:0] sampled_s_axi_wstrb;
    reg sampled_s_axi_wvalid;
    reg sampled_s_axi_bready;
    reg [7:0] sampled_s_axi_araddr;
    reg sampled_s_axi_arvalid;
    reg sampled_s_axi_rready;
    reg sampled_m_axi_arready;
    reg [31:0] sampled_m_axi_rdata;
    reg [1:0] sampled_m_axi_rresp;
    reg sampled_m_axi_rlast;
    reg sampled_m_axi_rvalid;
    reg sampled_m_axi_awready;
    reg sampled_m_axi_wready;
    reg [1:0] sampled_m_axi_bresp;
    reg sampled_m_axi_bvalid;
    always @(negedge clk) begin
        sampled_rst_n <= rst_n;
        sampled_s_axi_awaddr <= s_axi_awaddr;
        sampled_s_axi_awvalid <= s_axi_awvalid;
        sampled_s_axi_wdata <= s_axi_wdata;
        sampled_s_axi_wstrb <= s_axi_wstrb;
        sampled_s_axi_wvalid <= s_axi_wvalid;
        sampled_s_axi_bready <= s_axi_bready;
        sampled_s_axi_araddr <= s_axi_araddr;
        sampled_s_axi_arvalid <= s_axi_arvalid;
        sampled_s_axi_rready <= s_axi_rready;
        sampled_m_axi_arready <= m_axi_arready;
        sampled_m_axi_rdata <= m_axi_rdata;
        sampled_m_axi_rresp <= m_axi_rresp;
        sampled_m_axi_rlast <= m_axi_rlast;
        sampled_m_axi_rvalid <= m_axi_rvalid;
        sampled_m_axi_awready <= m_axi_awready;
        sampled_m_axi_wready <= m_axi_wready;
        sampled_m_axi_bresp <= m_axi_bresp;
        sampled_m_axi_bvalid <= m_axi_bvalid;
    end

    camera_core #(.SPLIT_BLEND(SPLIT_BLEND)) core (
        .clk(clk),
        .rst_n(sampled_rst_n),
        .s_axi_awaddr(sampled_s_axi_awaddr),
        .s_axi_awvalid(sampled_s_axi_awvalid),
        .s_axi_awready(s_axi_awready),
        .s_axi_wdata(sampled_s_axi_wdata),
        .s_axi_wstrb(sampled_s_axi_wstrb),
        .s_axi_wvalid(sampled_s_axi_wvalid),
        .s_axi_wready(s_axi_wready),
        .s_axi_bresp(s_axi_bresp),
        .s_axi_bvalid(s_axi_bvalid),
        .s_axi_bready(sampled_s_axi_bready),
        .s_axi_araddr(sampled_s_axi_araddr),
        .s_axi_arvalid(sampled_s_axi_arvalid),
        .s_axi_arready(s_axi_arready),
        .s_axi_rdata(s_axi_rdata),
        .s_axi_rresp(s_axi_rresp),
        .s_axi_rvalid(s_axi_rvalid),
        .s_axi_rready(sampled_s_axi_rready),
        .m_axi_araddr(m_axi_araddr),
        .m_axi_arlen(m_axi_arlen),
        .m_axi_arsize(m_axi_arsize),
        .m_axi_arburst(m_axi_arburst),
        .m_axi_arvalid(m_axi_arvalid),
        .m_axi_arready(sampled_m_axi_arready),
        .m_axi_rdata(sampled_m_axi_rdata),
        .m_axi_rresp(sampled_m_axi_rresp),
        .m_axi_rlast(sampled_m_axi_rlast),
        .m_axi_rvalid(sampled_m_axi_rvalid),
        .m_axi_rready(m_axi_rready),
        .m_axi_awaddr(m_axi_awaddr),
        .m_axi_awlen(m_axi_awlen),
        .m_axi_awsize(m_axi_awsize),
        .m_axi_awburst(m_axi_awburst),
        .m_axi_awvalid(m_axi_awvalid),
        .m_axi_awready(sampled_m_axi_awready),
        .m_axi_wdata(m_axi_wdata),
        .m_axi_wstrb(m_axi_wstrb),
        .m_axi_wlast(m_axi_wlast),
        .m_axi_wvalid(m_axi_wvalid),
        .m_axi_wready(sampled_m_axi_wready),
        .m_axi_bresp(sampled_m_axi_bresp),
        .m_axi_bvalid(sampled_m_axi_bvalid),
        .m_axi_bready(m_axi_bready)
    );
endmodule

module camera_core #(parameter integer SPLIT_BLEND=1) (
    input wire clk, rst_n,
    input wire [7:0] s_axi_awaddr,
    input wire s_axi_awvalid, output wire s_axi_awready,
    input wire [31:0] s_axi_wdata, input wire [3:0] s_axi_wstrb,
    input wire s_axi_wvalid, output wire s_axi_wready,
    output wire [1:0] s_axi_bresp, output wire s_axi_bvalid, input wire s_axi_bready,
    input wire [7:0] s_axi_araddr,
    input wire s_axi_arvalid, output wire s_axi_arready,
    output wire [31:0] s_axi_rdata, output wire [1:0] s_axi_rresp,
    output wire s_axi_rvalid, input wire s_axi_rready,

    output wire [31:0] m_axi_araddr, output wire [7:0] m_axi_arlen,
    output wire [2:0] m_axi_arsize, output wire [1:0] m_axi_arburst,
    output wire m_axi_arvalid, input wire m_axi_arready,
    input wire [31:0] m_axi_rdata, input wire [1:0] m_axi_rresp,
    input wire m_axi_rlast, m_axi_rvalid, output wire m_axi_rready,
    output wire [31:0] m_axi_awaddr, output wire [7:0] m_axi_awlen,
    output wire [2:0] m_axi_awsize, output wire [1:0] m_axi_awburst,
    output wire m_axi_awvalid, input wire m_axi_awready,
    output wire [31:0] m_axi_wdata, output wire [3:0] m_axi_wstrb,
    output wire m_axi_wlast, m_axi_wvalid, input wire m_axi_wready,
    input wire [1:0] m_axi_bresp, input wire m_axi_bvalid, output wire m_axi_bready
);
    assign m_axi_arsize=3'd2;
    assign m_axi_awsize=3'd2;
    assign m_axi_arburst=2'b01;
    assign m_axi_awburst=2'b01;
    assign m_axi_wstrb=4'hf;
    localparam [1:0] IDLE=0, PREP=1, RESIZE=2, RECTIFY=3;
    reg [1:0] phase;
    reg done,error;
    reg [31:0] cycles,resize_cycles,rectify_cycles,mid_count,out_count,stalls;
    wire go;
    wire [31:0] input_base,mid_base,map_base,output_base,in_size,mid_size,out_size;
    control_regs regs(
        clk,rst_n,
        s_axi_awaddr,s_axi_awvalid,s_axi_awready,s_axi_wdata,s_axi_wstrb,
        s_axi_wvalid,s_axi_wready,s_axi_bresp,s_axi_bvalid,s_axi_bready,
        s_axi_araddr,s_axi_arvalid,s_axi_arready,s_axi_rdata,s_axi_rresp,
        s_axi_rvalid,s_axi_rready,phase,done,error,cycles,resize_cycles,
        rectify_cycles,mid_count,out_count,stalls,go,
        input_base,mid_base,map_base,output_base,in_size,mid_size,out_size);

    wire [15:0] iw=in_size[15:0], ih=in_size[31:16];
    wire [15:0] rw=mid_size[15:0], rh=mid_size[31:16];
    wire [15:0] ow=out_size[15:0], oh=out_size[31:16];
    wire legal=iw<=1280 && ih<=720 && iw>rw && ih>rh &&
        rw>=4 && rw<=640 && rh>=1 && rh<=360 &&
        ow>=4 && ow<=640 && oh>=1 && oh<=360 &&
        (iw[1:0]|rw[1:0]|ow[1:0])==0 &&
        (input_base[5:0]|mid_base[5:0]|map_base[5:0]|output_base[5:0])==0;
    wire prepare=go && legal;
    wire prepared,scanned,wr_done,wr_error,rd_error;
    wire first=phase==RESIZE, second=phase==RECTIFY;
    wire launch=phase==PREP && prepared;
    reg mid_ack;
    // With a large reduction, the last resized byte can precede the last input.
    // Drain both sides before repurposing the shared DMA.
    wire next_pass=first && scanned && (mid_ack || wr_done);
    wire start_dma=launch || next_pass;
    reg [19:0] input_words,mid_words,output_pixels;
    always @(posedge clk) if (prepare) begin
        input_words<=iw[10:2]*ih[9:0];
        mid_words<=rw[9:2]*rh[8:0];
        output_pixels<=ow[9:0]*oh[8:0];
    end

    wire [31:0] data;
    wire data_valid,byte_ready,advance;
    read_dma rd(
        clk,rst_n,start_dma,next_pass?map_base:input_base,
        next_pass?output_pixels:input_words,
        m_axi_araddr,m_axi_arlen,m_axi_arvalid,m_axi_arready,
        m_axi_rdata,m_axi_rresp,m_axi_rvalid,m_axi_rlast,m_axi_rready,
        data,data_valid,second?advance:byte_ready,rd_error);

    wire win_valid,remap_valid;
    wire [31:0] win_p,remap_p;
    wire [4:0] win_a,win_b,remap_a,remap_b;
    resize_window resize(
        clk,rst_n,prepare,launch,first,advance,iw[10:0],ih[10:0],rw[10:0],rh[10:0],
        prepared,data,data_valid,byte_ready,scanned,win_valid,win_p,win_a,win_b);

    wire pixel_valid;
    wire [7:0] pixel;
    wire transfer=pixel_valid && advance;
    rectify_banks mirror(
        clk,rst_n,launch,rw[10:0],rh[10:0],first && transfer,pixel,
        advance,second && data_valid,data,remap_valid,remap_p,remap_a,remap_b);

    bilinear #(.SPLIT_BLEND(SPLIT_BLEND)) sampler(
        clk,rst_n,advance,(first && win_valid) || (second && remap_valid),
        second?remap_p:win_p,second?remap_a:win_a,second?remap_b:win_b,
        pixel_valid,pixel);
    write_dma wr(
        clk,rst_n,start_dma,next_pass?output_base:mid_base,
        next_pass?{2'b0,output_pixels[19:2]}:mid_words,
        pixel,pixel_valid,advance,m_axi_awaddr,m_axi_awlen,m_axi_awvalid,
        m_axi_awready,m_axi_wdata,m_axi_wvalid,m_axi_wlast,m_axi_wready,
        m_axi_bresp,m_axi_bvalid,m_axi_bready,wr_done,wr_error);

    always @(posedge clk) begin
        if (!rst_n || go) begin
            phase<=rst_n && legal ? PREP : IDLE;
            done<=rst_n && !legal;
            error<=rst_n && !legal;
            mid_ack<=0;
            cycles<=0; resize_cycles<=0; rectify_cycles<=0;
            mid_count<=0; out_count<=0; stalls<=0;
        end else if (phase!=IDLE) begin
            cycles<=cycles+1;
            if (rd_error || wr_error) error<=1;
            if (!advance) stalls<=stalls+1;
            if (launch) phase<=RESIZE;
            if (first) begin
                resize_cycles<=resize_cycles+1;
                if (transfer) mid_count<=mid_count+1;
                if (wr_done) mid_ack<=1;
                if (next_pass) phase<=RECTIFY;
            end
            if (second) begin
                rectify_cycles<=rectify_cycles+1;
                if (transfer) out_count<=out_count+1;
                if (wr_done) begin
                    phase<=IDLE;
                    done<=1;
                end
            end
        end
    end
endmodule
