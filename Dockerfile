# Python 3.13.18, multi-platform index (includes linux/amd64 and linux/arm64).
FROM python:3.15-slim@sha256:08a4c22c92b79ec821a7ad49768480039ee5b7accac3955228e75366e30abc8e
# Apply the Debian trixie fixes for CVE-2026-124851 and CVE-2026-135901.
# The dated archive still requires Debian's signature; only its expiry check is disabled.
RUN printf '%s\n' 'deb [check-valid-until=no signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] https://snapshot.debian.org/archive/debian-security/20261203T000000Z/ trixie-security main' > /tmp/pbk-security.list \
    && apt-get -o Dir::Etc::sourcelist=/tmp/pbk-security.list -o Dir::Etc::sourceparts=- update \
    && apt-get -o Dir::Etc::sourcelist=/tmp/pbk-security.list -o Dir::Etc::sourceparts=- install -y --no-install-recommends --only-upgrade \
        libzstd1=1.5.7+dfsg-1+deb13u1 login.defs=1:4.17.4-2+deb13u1 passwd=1:4.17.4-2+deb13u1 \
    && rm -rf /var/lib/apt/lists/* /tmp/pbk-security.list
WORKDIR /app
COPY requirements/deployment-requirements.txt requirements/build-requirements.txt ./requirements/
COPY pyproject.toml README.md LICENSE ./
COPY blob_filename_fix ./blob_filename_fix
COPY polyglotblobkit ./polyglotblobkit
RUN python -m pip --disable-pip-version-check install --no-cache-dir --require-hashes --only-binary=:all: \
        -r requirements/deployment-requirements.txt -r requirements/build-requirements.txt \
    && python -m pip --disable-pip-version-check install --no-cache-dir --no-index --no-build-isolation --no-deps . \
    && python -m pip uninstall --yes setuptools \
    && python -m pip check \
    && python -m pip uninstall --yes pip \
    && rm /usr/local/lib/python3.13/ensurepip/_bundled/pip-*.whl \
    && groupadd --system --gid 10001 pbk \
    && useradd --system --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin pbk
USER 10001:10001
EXPOSE 8080
CMD ["uvicorn", "polyglotblobkit.http.deploy:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--no-access-log", "--workers", "1"]
