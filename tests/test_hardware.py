import json

from zzzyra_installer import hardware


def test_partitions_are_listed_under_their_disk(monkeypatch):
    partition = {"path": "/dev/sda1", "size": 2**30, "type": "part", "fstype": "vfat", "partlabel": "EFI"}

    def lsblk(command):
        disk = {"path": "/dev/sda", "size": 40 * 2**30, "model": "Disk", "type": "disk"}
        # lsblk nests partitions only when the NAME column is asked for.
        if "NAME" not in command[-1].split(","):
            return json.dumps({"blockdevices": [disk, partition]})
        return json.dumps({"blockdevices": [{**disk, "children": [partition]}]})

    monkeypatch.setattr(hardware, "_run", lsblk)
    assert [part.path for part in hardware.detect_disks()[0].partitions] == ["/dev/sda1"]


def test_the_installation_medium_is_not_offered(monkeypatch):
    disk = {"size": 40 * 2**30, "model": "Disk", "type": "disk"}
    stick = {**disk, "path": "/dev/sdc", "rm": True, "children": [{"path": "/dev/sdc2", "label": "VTOYEFI", "type": "part"}]}
    listed = [{**disk, "path": "/dev/sda"}, {**disk, "path": "/dev/sdb"}, stick]

    def run(command):
        if command[0] == "blkid":
            return "/dev/sda1\n"
        if command[0] == "findmnt":
            return ""
        if "-nslo" in command:
            return "/dev/sda1 part\n/dev/sda  disk\n"
        return json.dumps({"blockdevices": listed})

    monkeypatch.setattr(hardware, "_run", run)
    monkeypatch.setattr(hardware, "_kernel_cmdline", lambda: "archisosearchuuid=2026-01-01 quiet")
    assert [d.path for d in hardware.detect_disks()] == ["/dev/sdb"]
