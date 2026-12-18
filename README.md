# thunderbolt-net-apple-m5

Thunderbolt networking between a Linux host with an AMD USB4 controller and an Apple M5 Mac, which the stock
`thunderbolt_net` driver cannot do: the link comes up, but no frame crosses it.

Tested pair: Dell G15 5525 (AMD Rembrandt USB4, Arch Linux, kernel 7.2.9) and a MacBook Air with Apple M5 (macOS 26.6),
over one 40 Gb/s USB4 cable.

## The problem

- The cable links at 40 Gb/s, the two hosts see each other, and both advertise the ThunderboltIP service.
- The Linux side counts every frame from the Mac as `rx_crc_errors` and receives nothing.
- The Mac receives nothing either: its Thunderbolt port shows 0 input packets and 0 input errors.
- A cable swap, `e2e=0`, `thunderbolt.clx=0`, and turning TSO off on the Mac change nothing.

## The cause

With the Linux receive ring in raw mode, the frames the M5 sends arrive with their 4 checksum bytes. Every frame ends in a
**CRC-32C (Castagnoli) over the 12-byte ThunderboltIP header plus the data, stored little-endian**. The AMD USB4
controller's frame-mode CRC is a different one, so it flags the Mac's frames, and the Mac drops the AMD controller's
frames in hardware before macOS counts them.

`tools/identify-frame-crc.py` reproduces the finding on your own pair (see below).

## The fix

A patched `thunderbolt_net`, based on [riverscn/thunderbolt-net-dkms](https://github.com/riverscn/thunderbolt-net-dkms)
v0.4.0 (itself upstream Linux 7.2.9 plus RX normalization for macOS TSO):

| Parameter | What it does |
|---|---|
| `tx_raw=1` | The transmit ring runs in raw mode. Each ThunderboltIP frame carries at most 240 bytes of data, so it is one 256-byte packet, and the driver appends the CRC-32C the Mac checks. TSO is off while it is on. |
| `ignore_crc=1` | Received frames are not dropped for the controller's CRC flag. They are intact, and IP and TCP keep their own checksums. |
| `crc_debug=N` | Log the next N received frames that carry the CRC flag (debug). |
| `rx_raw=1` | Receive ring in raw mode: log raw frames with their CRC bytes, for `tools/identify-frame-crc.py` (debug; no traffic flows). |
| `tx_sof`, `rx_sof_extra` | Start-of-frame PDF values (debug; leave them alone). |

Measured over the cable with ssh, 300 MB each way: **Mac to Linux 900 MB/s, Linux to Mac 256 MB/s**. The Linux-to-Mac
direction is held back by the small raw frames and the software CRC; there is room to improve it.

## Install

Needs `dkms` and the headers of the exact running kernel (Arch: `linux-headers`; Debian/Ubuntu: `linux-headers-$(uname -r)`).

```sh
git clone https://github.com/akv2011/thunderbolt-net-apple-m5.git
cd thunderbolt-net-apple-m5
sudo ./install.sh
sudo modprobe -r thunderbolt_net && sudo modprobe thunderbolt_net
```

`install.sh` builds the module with DKMS (rebuilt for new kernels) and installs
`/etc/modprobe.d/thunderbolt-net-apple-m5.conf` with `tx_raw=1 ignore_crc=1`. If the link does not come back after the
reload, unplug and replug the cable.

Give both ends an address on the link, for example:

```sh
# Linux (systemd-networkd), /etc/systemd/network/10-thunderbolt0.network
[Match]
Name=thunderbolt0
[Network]
Address=10.77.0.1/30
```
```sh
# macOS
sudo networksetup -setmanual "Thunderbolt Bridge" 10.77.0.2 255.255.255.252
```

macOS's firewall in stealth mode ignores pings, so test with `ssh` or `nc` rather than `ping`.

Remove: `sudo dkms remove thunderbolt-net-apple-m5/1.0.0 --all`, delete the modprobe file, reload the module.

## Check your own pair

```sh
sudo modprobe -r thunderbolt_net && sudo modprobe thunderbolt_net rx_raw=1 crc_debug=20
# wait a few seconds for the Mac to send ARP and mDNS, then:
sudo dmesg | python3 tools/identify-frame-crc.py
```

Each frame prints the CRC variant that matches it. If your Mac uses something other than CRC-32C over header and data,
little-endian, open an issue with that output and the two machine models.

## Status

Experimental. Tested on one AMD host and one M5 Mac. Other Apple silicon generations, Intel hosts, and Mac-to-Mac links
are untested here (two Macs need nothing from this; macOS talks to macOS as is). It changes only the network driver, not
the Thunderbolt core.

## License

GPL-2.0-only, as the Linux driver and thunderbolt-net-dkms it is built on. See `LICENSE`, `NOTICE.md` and `AUTHORS`.
