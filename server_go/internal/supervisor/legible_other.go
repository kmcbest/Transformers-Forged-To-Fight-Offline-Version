//go:build !linux

package supervisor

import "os/exec"

func configureSysProcAttr(cmd *exec.Cmd) {}
