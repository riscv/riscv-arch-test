## External Debug Tests

ACT does not presently certify External Debug, which is not part of RVA23, but these tests are available for DUTs that implement it.

External Debug is different than other riscv-arch-test suites. It cannot be tested by running instructions on a DUT; instead, it must manipulate a Debug Transport Module (DTM) via JTAG or a platform-specific protocol. Moreover, the External Debug features consist of the Sdext extension, Debug Module (DM), and DTM all working together. There is no way to exercise Sdext features without a DM, and the DTM is the standard way to access the DM. Therefore, these three parts of External Debug are tested as a whole, with a platform-specific External Debug Abstraction Layer (EDAL) defining how DM accesses reach the device-under-test (DUT).

The DM is tested in two ways:

- Register reads and writes
- Abstract commands (composed from multiple reads & writes)

Much of the External Debug spec describes optional features. The External Debug test suite will query the DUT to identify its capabilities, report the features available, and test only those features. So far it finds only the number of harts, and the tests assume the other features that they use.

To run the tests, use the `extdebug` command from the root of the repository. This runs them on every Spike config and on one cvw config:

```bash
uv run extdebug -c spike -c cvw-rv64gc
```

The simulators must be on `PATH`. `uv run extdebug --help` describes the options and what cvw needs.

Plans:

- Create DM tests implemented in terms of register reads and writes
- Create reporting infrastructure
- Implement EDAL for Spike, Whisper, ImperasDV, CVW debug branch
- Run and fix DM tests
- Create Abstract Command Test Plan for each set of mostly optional commands
- Create another abstraction to specify Abstract Commands
- Run and test abstract commands
- Create Sdext test plan
- Run
