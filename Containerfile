# Stage 1 — build whisper.cpp with Vulkan backend
FROM registry.fedoraproject.org/fedora:44 AS builder

RUN dnf install -y --setopt=install_weak_deps=False \
        cmake gcc gcc-c++ git make \
        vulkan-headers vulkan-loader vulkan-loader-devel glslang glslc \
        spirv-headers-devel \
    && dnf clean all

WORKDIR /build
RUN git clone --depth 1 https://github.com/ggerganov/whisper.cpp.git
WORKDIR /build/whisper.cpp
RUN cmake -B build \
        -DGGML_VULKAN=ON \
        -DCMAKE_BUILD_TYPE=Release \
        -DBUILD_SHARED_LIBS=OFF \
        -DWHISPER_BUILD_TESTS=OFF \
        -DVulkan_INCLUDE_DIR=/usr/include \
        -DVulkan_LIBRARY=/usr/lib64/libvulkan.so \
    && cmake --build build -j"$(nproc)" --target whisper-cli

# Stage 2 — runtime image
FROM registry.fedoraproject.org/fedora:44

COPY --from=builder /build/whisper.cpp/build/bin/whisper-cli /usr/local/bin/whisper-cli

WORKDIR /app
COPY requirements.txt .

RUN dnf install -y --setopt=install_weak_deps=False \
        python3 python3-pip python3-setuptools \
        python3-gobject gobject-introspection gtk4 gtk4-layer-shell \
        vulkan-loader mesa-vulkan-drivers \
        pipewire-libs \
        portaudio \
        pulseaudio-libs alsa-plugins-pulseaudio \
        wtype ydotool \
        gcc python3-devel \
    && pip3 install --no-cache-dir -r requirements.txt \
    && dnf remove -y gcc python3-devel \
    && dnf clean all \
    && printf 'pcm.!default {\n    type pulse\n}\nctl.!default {\n    type pulse\n}\n' > /etc/asound.conf \
    && mkdir -p /root/.config/pulse

COPY src/ ./src/
COPY config/ ./config/
COPY scripts/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh && mkdir -p /app/models

VOLUME ["/app/models"]

ENTRYPOINT ["/entrypoint.sh"]
CMD ["python3", "/app/src/main.py"]
