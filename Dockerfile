FROM python:3.14-slim-trixie AS compiler
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential binutils-arm-none-eabi libpng-dev pkg-config && rm -rf /var/lib/apt/lists/*
WORKDIR /work
COPY build/archives/agbcc.tar.gz build/archives/pokefirered.tar.gz ./
RUN mkdir agbcc game && tar xf agbcc.tar.gz -C agbcc --strip-components=1 && \
    tar xf pokefirered.tar.gz -C game --strip-components=1 && \
    cd agbcc && ./build.sh && ./install.sh ../game
WORKDIR /work/game
RUN make -j6 && sha1sum -c firered.sha1
COPY agente /work/projeto/agente
COPY tools/preparar.py /work/projeto/tools/
RUN python /work/projeto/tools/preparar.py /work/game && make -j6 && mkdir /out && \
    cp pokefirered.gba /out/pallet-agente.gba && cp pokefirered.map /out/pallet-agente.map
FROM scratch
COPY --from=compiler /out/ /

