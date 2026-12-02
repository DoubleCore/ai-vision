//go:build !windows

package cli

import (
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"

	"github.com/antgroup/ai-vision/aivision-cli/internal/deploy/components"
	"gopkg.in/yaml.v3"
)

const releaseManifestVar = "AIVISION_RELEASE_MANIFEST_BASE64"

// Use the deployment parser's scalar conversion and reject trailing documents
// when writing a new private file; silently dropping one could discard settings.
func readUpgradeVars(path string) (map[string]string, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer file.Close()
	decoder := yaml.NewDecoder(file)
	var values map[string]any
	if err := decoder.Decode(&values); err != nil && !errors.Is(err, io.EOF) {
		return nil, fmt.Errorf("%s must contain a flat YAML mapping with unique keys", path)
	}
	if err := decoder.Decode(new(any)); !errors.Is(err, io.EOF) {
		return nil, fmt.Errorf("%s must contain only one YAML document", path)
	}
	return scalarVars(path, values)
}

func writeUpgradeVars(stage, officialVars, baseVars string) ([]string, error) {
	release, err := readUpgradeVars(filepath.Join(stage, officialVars))
	if err != nil {
		return nil, err
	}
	merged := map[string]string{}
	if baseVars != "" {
		merged, err = readUpgradeVars(baseVars)
		if err != nil {
			return nil, fmt.Errorf("read --base-vars: %w", err)
		}
	}
	manifest, err := os.ReadFile(filepath.Join(stage, "release-manifest.json"))
	if err != nil {
		return nil, err
	}
	embedded, err := base64.StdEncoding.DecodeString(release[releaseManifestVar])
	var trusted, supplied map[string]any
	if err != nil || json.Unmarshal(manifest, &trusted) != nil || json.Unmarshal(embedded, &supplied) != nil || !reflect.DeepEqual(trusted, supplied) {
		return nil, fmt.Errorf("%s does not match release-manifest.json", releaseManifestVar)
	}
	images, ok := trusted["images"].(map[string]any)
	if !ok {
		return nil, errors.New("release manifest is missing image pins")
	}
	var pins []string
	for key, component := range components.ServiceImageComponents() {
		roleKey := components.DisplayVar(key)
		pin, legacy := release[key]
		if rolePin, present := release[roleKey]; present {
			if legacy && rolePin != pin {
				return nil, fmt.Errorf("%s has conflicting %s and %s", officialVars, key, roleKey)
			}
			pin = rolePin
		}
		prefix := components.ProductImageRegistry + "/" + component.ID + "@sha256:"
		digest, prefixed := strings.CutPrefix(pin, prefix)
		if !prefixed || len(digest) != 64 || strings.ToLower(digest) != digest || images[component.DockerName] != pin {
			return nil, fmt.Errorf("%s requires the manifest's official digest for %s", officialVars, key)
		}
		if _, err := hex.DecodeString(digest); err != nil {
			return nil, fmt.Errorf("invalid image digest for %s", key)
		}
		// Emit keys understood by older CLIs too. Remove a prior role alias
		// because it would otherwise take precedence over the new pin.
		delete(merged, roleKey)
		merged[key] = pin
		pins = append(pins, key+"="+pin)
	}
	merged[releaseManifestVar] = release[releaseManifestVar]
	data, err := yaml.Marshal(merged)
	if err != nil {
		return nil, err
	}
	if err := os.WriteFile(filepath.Join(stage, "upgrade.vars.yaml"), data, 0600); err != nil {
		return nil, err
	}
	sort.Strings(pins)
	return pins, nil
}
