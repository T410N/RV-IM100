`include "./branch.vh"
`include "./itype.vh"
`include "./load.vh"
`include "./rtype.vh"
`include "./store.vh"
`include "./opcode.vh"
`include "./csr.vh"

module InstructionMemory (
    input [31:0] pc,
    output reg [31:0] instruction,

	input [31:0] rom_address,
	output reg [31:0] rom_read_data
);

	reg [31:0] data [0:16383];
	
	initial begin
        $readmemh("./dhrystone_RV32I_45MHz.mem", data);
		// R2: trap-handler stub at word 7000 removed (stub-free ROM); mtvec reset value unchanged, software installs its handler.
	end
	
	always @(*) begin
		instruction = data[pc[31:2]];
	end

	wire rom_access = (rom_address[31:16] == 16'h0000);
    always @(*) begin
        if (rom_access) begin
            rom_read_data = data[rom_address[15:2]];
        end else begin
            rom_read_data = 32'b0;
        end
    end

endmodule