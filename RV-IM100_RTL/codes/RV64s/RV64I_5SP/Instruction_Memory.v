`include "./branch_funct3.vh"
`include "./itype_funct3.vh"
`include "./load_funct3.vh"
`include "./rtype_funct3.vh"
`include "./store_funct3.vh"
`include "./opcode.vh"
`include "./csr_funct3.vh"

module InstructionMemory #(
    parameter XLEN = 64
)(
    input [XLEN-1:0] pc,
    output reg [31:0] instruction,

	input [XLEN-1:0] rom_address,
	output reg [XLEN-1:0] rom_read_data
);

	reg [31:0] data [0:16383];
	
	initial begin
        $readmemh("./coremark_RV64I_39.58333MHz.mem", data);
		// R2: trap-handler stub at word 7000 removed (stub-free ROM); mtvec reset value unchanged, software installs its handler.
	end
	
	always @(*) begin
		instruction = data[pc[31:2]];
	end

	wire rom_access = (rom_address[31:16] == 16'h0000);
    always @(*) begin
    if (rom_access) begin
        rom_read_data = {data[{rom_address[15:3], 1'b1}], data[{rom_address[15:3], 1'b0}]};
    end 
    else begin
        rom_read_data = 64'b0;
    end
end

endmodule