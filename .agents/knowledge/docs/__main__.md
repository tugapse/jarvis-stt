# jarvis_stt/__main__.py

This file serves as the entry point for the jarvis_stt package, executing the main command-line interface logic.

## Look here to
- How do I start the jarvis_stt application from the command line?
- Where is the primary CLI execution logic located?
- How can I ensure the application exits correctly after running?

## Not here
- The specific arguments or options available to the CLI: see [cli.md](/jarvis_stt/cli.md).

## How it works
### Application Entry
1. The script executes `main()` imported from `jarvis_stt.cli`.
2. The return value of `main()` is passed to `sys.exit()`, terminating the process with the appropriate exit code.

## Changing it
### Changing the CLI Entry Point
1. Modify the import statement to point to a different entry function within the package.
2. Update the call to `sys.exit()` if the new entry point returns a different type or requires specific handling.

## Contracts & pitfalls
- The application relies entirely on `jarvis_stt.cli.main()` to handle all command-line parsing and execution flow.
- The script must ensure that the exit code returned by `main()` is correctly propagated to the operating system shell.

## Configuration
No configuration.
