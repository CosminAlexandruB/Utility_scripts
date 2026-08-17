#!/usr/bin/env python3
"""NGE100 CH1 power-cycle + SSH flash stress loop.
Order on kill: disable PSU channel output, then Ctrl+C on remote process.
"""
import random
import sys
import time
import paramiko
import pyvisa
# --- PSU ---
RESOURCE = "TCPIP::172.23.60.81::INSTR"
VOLTAGE_V = 24.0
CURRENT_A = 1.4
CHANNEL = 3
# --- Target board ---
SSH_HOST = "172.29.8.224"
SSH_USER = "root"
SSH_PASSWORD = "123456"
FLASH_CMD = (
    "cwprelay_flash -i rst_eth2 -d 0 -m FF:FF:FF:FF:FF:FF "
    "-f ./cwp_relaya_r6908_trunk_dirty_1786721019.bit"
)
BOOT_WAIT_S = 10
KILL_WAIT_MIN_S = 5
KILL_WAIT_MAX_S = 40
OFF_WAIT_S = 5
SSH_TIMEOUT_S = 20
def open_psu():
    rm = pyvisa.ResourceManager()
    print("Available resources:", rm.list_resources())
    psu = rm.open_resource(RESOURCE)
    psu.write_termination = "\n"
    psu.read_termination = "\n"
    psu.timeout = 5000
    print("Connected:", psu.query("*IDN?").strip())
    psu.write(f"INST OUT{CHANNEL}")
    psu.write(f"VOLT {VOLTAGE_V}")
    psu.write(f"CURR {CURRENT_A}")
    print(
        f"CH{CHANNEL} programmed: {float(psu.query('VOLT?'))} V, "
        f"{float(psu.query('CURR?'))} A"
    )
    return psu
def psu_output_on(psu) -> None:
    psu.write(f"INST OUT{CHANNEL}")
    psu.write("OUTP:SEL ON")
    psu.write("OUTP:GEN ON")
    print("PSU output ON")
def psu_output_off(psu) -> None:
    psu.write(f"INST OUT{CHANNEL}")
    psu.write("OUTP:SEL OFF")
    print("PSU output OFF")
def drain(chan, wait_s: float = 0.3) -> str:
    time.sleep(wait_s)
    out = ""
    while chan.recv_ready():
        out += chan.recv(65535).decode(errors="replace")
    if out:
        print(out, end="" if out.endswith("\n") else "\n")
    return out
def ssh_start_flash():
    """Connect, start flash, return (client, chan) while flash is still running."""
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    print(f"SSH {SSH_USER}@{SSH_HOST} ...")
    client.connect(
        SSH_HOST,
        username=SSH_USER,
        password=SSH_PASSWORD,
        timeout=SSH_TIMEOUT_S,
        allow_agent=False,
        look_for_keys=False,
    )
    chan = client.invoke_shell(width=120, height=40)
    chan.settimeout(SSH_TIMEOUT_S)
    drain(chan, 1.0)
    for cmd in ("rw", "cd /tmp", FLASH_CMD):
        print(f"$ {cmd}")
        chan.send(cmd + "\n")
        drain(chan, 0.5)
    return client, chan
def ssh_interrupt_and_close(client, chan) -> None:
    print("Sending Ctrl+C to remote shell")
    try:
        chan.send("\x03")
        drain(chan, 1.0)
    except Exception as exc:
        print(f"Ctrl+C / drain error: {exc}", file=sys.stderr)
    try:
        chan.close()
    except Exception:
        pass
    try:
        client.close()
    except Exception:
        pass
    print("SSH session closed")
def main() -> None:
    psu = open_psu()
    cycle = 0
    try:
        while True:
            cycle += 1
            print(f"\n===== Cycle {cycle} =====")
            psu_output_on(psu)
            print(f"Waiting {BOOT_WAIT_S} s for boot ...")
            time.sleep(BOOT_WAIT_S)
            client = None
            chan = None
            try:
                client, chan = ssh_start_flash()
                wait_s = random.uniform(KILL_WAIT_MIN_S, KILL_WAIT_MAX_S)
                print(f"Flash running; killing in {wait_s:.1f} s ...")
                deadline = time.time() + wait_s
                while time.time() < deadline:
                    drain(chan, 0.2)
                # 1) disable PSU first
                psu_output_off(psu)
                # 2) then interrupt remote process
                ssh_interrupt_and_close(client, chan)
                client = None
                chan = None
            except Exception as exc:
                print(f"SSH/flash error: {exc}", file=sys.stderr)
                psu_output_off(psu)
                if client is not None and chan is not None:
                    ssh_interrupt_and_close(client, chan)
            print(f"Waiting {OFF_WAIT_S} s before next cycle ...")
            time.sleep(OFF_WAIT_S)
    except KeyboardInterrupt:
        print("\nStopped by user (Ctrl+C locally)")
    finally:
        try:
            psu_output_off(psu)
        except Exception:
            pass
        psu.close()
        print("PSU closed")
if __name__ == "__main__":
    main()