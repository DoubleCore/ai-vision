//go:build !windows

package cli

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"fmt"
	"io"
	"net/http"
	"os"
	"path"
	"path/filepath"
	"strings"
	"testing"
)

type releaseTransport map[string]string

func (assets releaseTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	body, ok := assets[path.Base(req.URL.Path)]
	status := http.StatusOK
	if !ok {
		status = http.StatusNotFound
	}
	return &http.Response{StatusCode: status, Body: io.NopCloser(strings.NewReader(body))}, nil
}

func TestReleasePrepareVersionTags(t *testing.T) {
	for _, test := range []struct {
		tag      string
		accepted bool
	}{
		{tag: "v0.6.2", accepted: true},
		{tag: "v0.6.2-rc.1", accepted: true},
		{tag: "v0.6.2-rc.0", accepted: true},
		{tag: "0.6.2-beta.2", accepted: true},
		{tag: "v0.6.2-preview-03.A", accepted: true},
		{tag: "v0.6.2-daily.20280229", accepted: true},
		{tag: "v0.6.2-daily.20280229.2", accepted: true},
		{tag: "v0.6.2-daily.20260229"},
		{tag: "v0.6.2-daily.20280229.1"},
		{tag: "v0.6.2-daily.nodate"},
		{tag: "v0.6.2-dev.20261202.2"},
		{tag: "v0.6.2-preview..2"},
		{tag: "daily"},
		{tag: "dev"},
		{tag: "latest"},
	} {
		t.Run(test.tag, func(t *testing.T) {
			// An existing output stops valid tags before any network requests.
			err := cmdRelease([]string{"prepare", "--version", test.tag, "--output", t.TempDir()})
			if err == nil || strings.Contains(err.Error(), "already exists") != test.accepted {
				t.Fatalf("expected tag acceptance %v, got %v", test.accepted, err)
			}
		})
	}
}

func TestPrepareReleaseVerifiesBeforePublishing(t *testing.T) {
	var archive bytes.Buffer
	gz := gzip.NewWriter(&archive)
	tw := tar.NewWriter(gz)
	exe := "fixture binary"
	if err := tw.WriteHeader(&tar.Header{Name: "aiv", Mode: 0755, Size: int64(len(exe))}); err != nil {
		t.Fatal(err)
	}
	if _, err := io.WriteString(tw, exe); err != nil {
		t.Fatal(err)
	}
	if err := tw.Close(); err != nil {
		t.Fatal(err)
	}
	if err := gz.Close(); err != nil {
		t.Fatal(err)
	}
	const tag = "v0.6.2-rc.2"
	const version = "0.6.2-rc.2"
	const cli = "aiv-linux-x64.tar.gz"
	const vars = "release-seekdb.vars.yaml"
	const manifest = "release-manifest.json"
	for _, test := range []struct {
		name              string
		change            func(releaseTransport)
		wantErr           string
		trailingSeparator bool
	}{
		{name: "valid kit"},
		{name: "valid kit with trailing slash", trailingSeparator: true},
		{name: "wrong hash", change: func(a releaseTransport) {
			a[vars] = "corrupted"
		}, wantErr: "SHA-256 mismatch"},
		{name: "wrong release", change: func(a releaseTransport) {
			a[manifest] = strings.Replace(a[manifest], "rc.2", "rc.3", 1)
			a["SHA256SUMS"] = makeReleaseChecksums(a)
		}, wantErr: "manifest does not identify"},
		{name: "missing archive", change: func(a releaseTransport) {
			delete(a, cli)
		}, wantErr: "HTTP 404"},
	} {
		t.Run(test.name, func(t *testing.T) {
			assets := releaseTransport{
				manifest: `{"source_repository":"antgroup/ai-vision","release_tag":"v0.6.2-rc.2","product_version":"0.6.2-rc.2"}`,
				vars:     "OB_BACKEND: seekdb\n",
				cli:      archive.String(),
			}
			assets["SHA256SUMS"] = makeReleaseChecksums(assets)
			if test.change != nil {
				test.change(assets)
			}
			work := t.TempDir()
			dest := filepath.Join(work, "new directory")
			if test.trailingSeparator {
				dest += string(os.PathSeparator)
			}
			client := &http.Client{Transport: assets}
			prepare := func() error {
				return prepareRelease(client, "https://fixture.invalid/"+tag, tag, version, cli, vars, dest)
			}
			err := prepare()
			if test.wantErr != "" {
				if err == nil || !strings.Contains(err.Error(), test.wantErr) {
					t.Fatalf("expected %q, got %v", test.wantErr, err)
				}
				entries, err := os.ReadDir(work)
				if err != nil || len(entries) != 0 {
					t.Fatalf("partial download left behind: %v (%v)", entries, err)
				}
				return
			}
			if err != nil {
				t.Fatal(err)
			}
			binary := filepath.Join(dest, "aiv")
			got, err := os.ReadFile(binary)
			if err != nil || string(got) != exe {
				t.Fatalf("unexpected binary %q (%v)", got, err)
			}
			for _, name := range []string{manifest, vars} {
				got, err := os.ReadFile(filepath.Join(dest, name))
				if err != nil || string(got) != assets[name] {
					t.Fatalf("unexpected contents for %s (%v)", name, err)
				}
			}
			if err := prepare(); err == nil || !strings.Contains(err.Error(), "already exists") {
				t.Fatalf("existing kit should be preserved: %v", err)
			}
		})
	}
}

func makeReleaseChecksums(assets releaseTransport) string {
	var sums strings.Builder
	for name, data := range assets {
		if name != "SHA256SUMS" {
			fmt.Fprintf(&sums, "%x  %s\n", sha256.Sum256([]byte(data)), name)
		}
	}
	return sums.String()
}
