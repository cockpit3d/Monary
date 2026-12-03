# Monary Web (experimental)

Run from repository root:

    python3 -m http.server 3000 --bind 127.0.0.1 --directory web

Then open http://127.0.0.1:3000 in a browser actually running on the machine whose CPU you intend to use. For authorized cloud previews, bind 0.0.0.0 instead and use the platform's preview URL; note that the code runs on the browser host, not necessarily the cloud instance serving the page.

Click the consent checkbox and Start. The default benchmark is offline, lasts approximately 30 seconds after initialization, and earns no XMR. Workers are stopped on hidden tabs or explicit stop. About 300 MiB per worker, one by default.

The experimental live option requires a separately configured, authorized wss:// endpoint speaking JSON-RPC Stratum and an explicit login. This is not a raw TCP connection or a way around a proxy filter. Neuron does not currently provide such an endpoint. No live web mining was tested. Do not ignore certificate errors.

The WASM build uses the repository's RandomX reference portable interpreter in light mode with Berkeley SoftFloat (commit afdc157e71f0d97508301ac0965defead49c679b) for the four rounding modes. Three official rx/0 vectors passed under Node WASM on Neuron; performance about 0.79 H/s per worker in that short test while the native miner was running. No native AVX-512 or JIT acceleration. Browser execution and live WSS integration remain to be tested.

Rebuild: install Emscripten 3.1.73, obtain the pinned SoftFloat source, set SOFTFLOAT_DIR to its repository and run python3 web/build.py. Test with node web/test.cjs. The original RandomX and SoftFloat licenses accompany the compiled module.
