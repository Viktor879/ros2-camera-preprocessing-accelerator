// Timing fixture only. No AXI protocol assumptions or functional simulation.
// All bus signals see synchronous source or sink flops on the same routed
// clock as the unmodified camera_top. The pattern and feedback logic keep
// distinct paths alive even though only the clock goes to a package pin.
module camera_timing_shell(input wire clk);
    (* keep = "true", DONT_TOUCH = "TRUE", SHREG_EXTRACT = "NO" *)
    reg [99:0] launch = 100'd1;
    (* keep = "true", DONT_TOUCH = "TRUE", SHREG_EXTRACT = "NO" *)
    reg [172:0] capture = 173'd0;
    wire [172:0] observe;
    always @(posedge clk) begin
        capture <= observe;
        launch <= {launch[98:0], launch[99] ^ launch[62]}
                  ^ capture[99:0] ^ {27'd0, capture[172:100]};
    end

    (* KEEP_HIERARCHY = "yes" *)
    camera_top #(.SPLIT_BLEND(1)) dut (
        .clk(clk),
        .rst_n(launch[0]),
        .s_axi_awaddr(launch[8:1]),
        .s_axi_awvalid(launch[9]),
        .s_axi_awready(observe[0]),
        .s_axi_wdata(launch[41:10]),
        .s_axi_wstrb(launch[45:42]),
        .s_axi_wvalid(launch[46]),
        .s_axi_wready(observe[1]),
        .s_axi_bresp(observe[3:2]),
        .s_axi_bvalid(observe[4]),
        .s_axi_bready(launch[47]),
        .s_axi_araddr(launch[55:48]),
        .s_axi_arvalid(launch[56]),
        .s_axi_arready(observe[5]),
        .s_axi_rdata(observe[37:6]),
        .s_axi_rresp(observe[39:38]),
        .s_axi_rvalid(observe[40]),
        .s_axi_rready(launch[57]),
        .m_axi_araddr(observe[72:41]),
        .m_axi_arlen(observe[80:73]),
        .m_axi_arsize(observe[83:81]),
        .m_axi_arburst(observe[85:84]),
        .m_axi_arvalid(observe[86]),
        .m_axi_arready(launch[58]),
        .m_axi_rdata(launch[90:59]),
        .m_axi_rresp(launch[92:91]),
        .m_axi_rlast(launch[93]),
        .m_axi_rvalid(launch[94]),
        .m_axi_rready(observe[87]),
        .m_axi_awaddr(observe[119:88]),
        .m_axi_awlen(observe[127:120]),
        .m_axi_awsize(observe[130:128]),
        .m_axi_awburst(observe[132:131]),
        .m_axi_awvalid(observe[133]),
        .m_axi_awready(launch[95]),
        .m_axi_wdata(observe[165:134]),
        .m_axi_wstrb(observe[169:166]),
        .m_axi_wlast(observe[170]),
        .m_axi_wvalid(observe[171]),
        .m_axi_wready(launch[96]),
        .m_axi_bresp(launch[98:97]),
        .m_axi_bvalid(launch[99]),
        .m_axi_bready(observe[172])
    );
endmodule
