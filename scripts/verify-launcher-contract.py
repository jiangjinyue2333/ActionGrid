#!/usr/bin/env python3
"""Verify offline 7748/8565/8584/8593/9239/9259/803311/8031029/8031383 launcher contracts and optional 7748 semantics ABI.

Uses only Python's standard library and a caller-selected llvm-nm executable.
This never loads the shared library, talks to a device, or infers a new runtime profile.
"""

import argparse
import hashlib
import json
import lzma
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile


class ContractError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ContractError(message)


class Elf64:
    def __init__(self, data):
        self.data = data
        require(len(data) >= 64 and data[:7] == b"\x7fELF\x02\x01\x01",
                "ELF64 little-endian file expected")
        header = self.unpack("<HHIQQQIHHHHHH", 16)
        _, machine, version, _, phoff, shoff, _, ehsize, phsize, phnum, shsize, shnum, names = header
        require(machine == 183 and version == 1 and ehsize == 64, "AArch64 ELF header expected")
        require(phnum != 0xffff and shnum != 0 and names != 0xffff,
                "Extended or absent ELF tables are not supported by this baseline verifier")
        require((not phnum or phsize == 56) and shsize == 64, "Invalid ELF table entry size")
        self.read(phoff, phnum * phsize)
        self.read(shoff, shnum * shsize)
        self.loads = []
        for index in range(phnum):
            kind, flags, offset, address, _, size, memory_size, _ = self.unpack(
                "<IIQQQQQQ", phoff + index * phsize)
            self.read(offset, size)
            if kind == 1:
                require(size <= memory_size and address + memory_size < 1 << 64,
                        "Invalid PT_LOAD size")
                self.loads.append((offset, address, size, flags))
        sections = [self.unpack("<IIQQQQIIQQ", shoff + i * shsize) for i in range(shnum)]
        require(names < len(sections) and sections[names][1] == 3,
                "Invalid ELF section name table")
        name_table = self.read(sections[names][4], sections[names][5])
        self.sections = {}
        for section in sections:
            name_offset, kind, _, _, offset, size, *_ = section
            require(name_offset < len(name_table), "Invalid ELF section name offset")
            end = name_table.find(b"\x00", name_offset)
            require(end >= 0, "Unterminated ELF section name")
            name = name_table[name_offset:end].decode("ascii", errors="strict")
            if kind != 8:  # SHT_NOBITS has no file-backed payload.
                self.read(offset, size)
            require(name not in self.sections, "Duplicate ELF section name: " + name)
            self.sections[name] = (offset, size, kind)

    def read(self, offset, size):
        require(0 <= offset <= len(self.data) and 0 <= size <= len(self.data) - offset,
                f"ELF range outside file: offset={offset:#x}, size={size:#x}")
        return self.data[offset:offset + size]

    def unpack(self, form, offset):
        return struct.unpack(form, self.read(offset, struct.calcsize(form)))

    def virtual_bytes(self, address, size, executable=False):
        matches = [(offset + address - start, flags)
                   for offset, start, length, flags in self.loads
                   if start <= address and size <= length - (address - start)]
        require(len(matches) == 1, f"No unique file-backed PT_LOAD for {address:#x}+{size:#x}")
        offset, flags = matches[0]
        require(not executable or flags & 1, f"Address {address:#x} is not executable")
        return self.read(offset, size)

    def words(self, address, count):
        return struct.unpack("<" + "I" * count, self.virtual_bytes(address, count * 4, True))

    def debug_data(self):
        require(".gnu_debugdata" in self.sections, "Missing .gnu_debugdata")
        offset, size, kind = self.sections[".gnu_debugdata"]
        require(kind != 8, "Debug data must be file-backed")
        decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=128 * 1024 * 1024)
        data = decoder.decompress(self.read(offset, size), max_length=32 * 1024 * 1024 + 1)
        require(len(data) <= 32 * 1024 * 1024 and decoder.eof and not decoder.unused_data,
                "Oversized, incomplete, or trailing XZ debug data")
        Elf64(data)
        return data

    def exported_object(self, name):
        require(".dynsym" in self.sections and ".dynstr" in self.sections,
                "Missing dynamic export tables")
        offset, size, kind = self.sections[".dynsym"]
        string_offset, string_size, string_kind = self.sections[".dynstr"]
        require(kind == 11 and string_kind == 3 and size % 24 == 0,
                "Invalid dynamic export tables")
        strings = self.read(string_offset, string_size)
        matches = []
        for cursor in range(offset, offset + size, 24):
            start, info, visibility, section, address, length = self.unpack("<IBBHQQ", cursor)
            require(start < len(strings), "Invalid dynamic export name offset")
            end = strings.find(b"\x00", start)
            require(end >= 0, "Unterminated dynamic export name")
            if strings[start:end] == name.encode("ascii"):
                require(info == 0x11 and visibility & 3 == 0 and section != 0,
                        "Expected a global, defined, default-visible object: " + name)
                matches.append((address, length))
        require(len(matches) == 1, "No unique exported object: " + name)
        return matches[0]

    def plt_imports(self):
        require(all(name in self.sections for name in (".dynsym", ".dynstr", ".rela.plt")),
                "Missing dynamic import tables")
        symbol_offset, symbol_size, _ = self.sections[".dynsym"]
        string_offset, string_size, _ = self.sections[".dynstr"]
        relocation_offset, relocation_size, _ = self.sections[".rela.plt"]
        require(symbol_size % 24 == 0 and relocation_size % 24 == 0,
                "Invalid ELF64 dynamic symbol or PLT relocation size")
        strings = self.read(string_offset, string_size)
        imports = {}
        for cursor in range(relocation_offset, relocation_offset + relocation_size, 24):
            address, info, _ = self.unpack("<QQq", cursor)
            index = info >> 32
            require(info & 0xffffffff == 1026 and index < symbol_size // 24,
                    "Expected AArch64 JUMP_SLOT relocation with a valid symbol")
            name_offset, symbol_info, _, section, _, _ = self.unpack("<IBBHQQ", symbol_offset + index * 24)
            require(name_offset < len(strings), "Invalid dynamic import name offset")
            end = strings.find(b"\x00", name_offset)
            require(end >= 0, "Unterminated dynamic import name")
            if section == 0 and symbol_info & 15 == 2:
                require(address not in imports, "Duplicate imported PLT relocation")
                imports[address] = strings[name_offset:end].decode("ascii", errors="strict")
        return imports


def read_symbols(llvm_nm, sample, dynamic=False):
    command = [str(llvm_nm), "--demangle", "--print-size", "--defined-only"]
    if dynamic:
        command.append("--dynamic")
    command.append(str(sample))
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=60, check=False)
    require(result.returncode == 0, "llvm-nm failed: " + result.stderr.strip())
    symbols = {}
    for line in result.stdout.splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+[tTwW]\s+(.+)", line.strip())
        if match:
            address, size, name = match.groups()
            value = (int(address, 16), int(size, 16))
            symbols.setdefault(name, set()).add(value)
    require(symbols, "llvm-nm returned no defined function symbols")
    return symbols


def symbol(symbols, name):
    require(name in symbols, "Missing exact symbol: " + name)
    require(len(symbols[name]) == 1, "Ambiguous symbol: " + name)
    return next(iter(symbols[name]))


def signed(value, bits):
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def branch_target(address, word, link=False):
    require(word & 0xfc000000 == (0x94000000 if link else 0x14000000),
            f"Expected {'BL' if link else 'B'} at {address:#x}, found {word:08x}")
    return address + signed(word & 0x03ffffff, 26) * 4


def relative_address(address, word, register, page=False):
    require(word & 0x9f00001f == ((0x90000000 if page else 0x10000000) | register),
            f"Unexpected ADR{'P' if page else ''} at {address:#x}")
    delta = signed(((word >> 5) & 0x7ffff) << 2 | ((word >> 29) & 3), 21)
    return (address & ~0xfff) + delta * 4096 if page else address + delta


def dispatcher_table(elf, entry):
    words = elf.words(entry, 10)
    require(words[0] & 0xffc003ff == 0x51000008, "Dispatcher no longer subtracts opcode from w0")
    minimum = (words[0] >> 10) & 0xfff
    require(words[1] & 0xffc003ff == 0x7100011f, "Dispatcher index bound is not understood")
    maximum_index = (words[1] >> 10) & 0xfff
    require(words[2] & 0xff00001f == 0x54000008, "Dispatcher lacks expected unsigned bound branch")
    table = relative_address(entry + 12, words[3], 9, page=True)
    require(words[4] & 0xffc003ff == 0x91000129, "Unexpected dispatcher table offset instruction")
    table += (words[4] >> 10) & 0xfff
    moved_argument = words[5] == 0xaa0103e0
    cursor = 6 if moved_argument else 5
    base = relative_address(entry + cursor * 4, words[cursor], 10)
    require(words[cursor + 1:cursor + 4] == (0x7868792b, 0x8b0b094a, 0xd61f0140),
            "Dispatcher is not the expected halfword jump table")
    require(base == entry + (cursor + 4) * 4, "Unexpected dispatcher stub base")
    elf.virtual_bytes(table, (maximum_index + 1) * 2)
    return minimum, maximum_index, table, base, moved_argument


def opcode_target(elf, table_info, operation):
    minimum, maximum_index, table, base, moved_argument = table_info
    index = operation - minimum
    require(0 <= index <= maximum_index, f"Opcode {operation} is outside dispatcher table")
    displacement = struct.unpack("<H", elf.virtual_bytes(table + index * 2, 2))[0]
    stub = base + displacement * 4
    arguments = (() if moved_argument else (0xaa0103e0,)) + (0xaa0203e1, 0x2a0303e2, 0x2a0403e3)
    words = elf.words(stub, len(arguments) + 1)
    require(words[:-1] == arguments, f"Unexpected argument forwarding at stub {stub:#x}")
    target = branch_target(stub + len(arguments) * 4, words[-1])
    elf.virtual_bytes(target, 4, True)
    return stub, target


def direct_calls(elf, function):
    address, size = function
    require(size > 0 and size % 4 == 0, f"Invalid function size at {address:#x}")
    return [(address + i * 4, branch_target(address + i * 4, word, True))
            for i, word in enumerate(elf.words(address, size // 4))
            if word & 0xfc000000 == 0x94000000]


def import_at_plt(elf, imports, address):
    words = elf.words(address, 4)
    page = relative_address(address, words[0], 16, page=True)
    require(words[1] & 0xffc003ff == 0xf9400211 and words[3] == 0xd61f0220,
            f"Unexpected imported PLT load/branch at {address:#x}")
    offset = ((words[1] >> 10) & 0xfff) * 8
    require(words[2] == 0x91000210 | (offset << 10), f"Unexpected PLT GOT address at {address:#x}")
    require(page + offset in imports, f"PLT entry at {address:#x} does not target a function import")
    return imports[page + offset]


WIRE_PREFIX = "app_launcher::frb_generated::wire__crate__api__launcher_model__launcher_model_"
RECENTS_WIRE_PREFIX = "app_launcher::frb_generated::wire__crate__api__recents__recents_menu_api__"
DISPATCHER_IMPL = "app_launcher::frb_generated::pde_ffi_dispatcher_primary_impl"
RELOAD = "<app_launcher::launcher::data::launcher_model_internal::LauncherModelInternal>::maybe_trigger_workspace_reload"
DECODE = " as app_launcher::frb_generated::SseDecode>::sse_decode"
ITEM_TYPE = "app_launcher::api::model::database_info::ItemInfo"
ITEM_DECODE = "<" + ITEM_TYPE + DECODE
VECTOR_DECODE = "<alloc::vec::Vec<" + ITEM_TYPE + ">" + DECODE
DESERIALIZER_END = "<flutter_rust_bridge::codec::sse::SseDeserializer>::end"
GRID_GETTER_PREFIX = "<app_launcher::launcher::utils::device_configs::DeviceConfigs>::get_cell_count_"
MOTION_SCENE = "<engine_platform::embedding::scene::PlatformScene<safe_mode::safe_launcher_ui::SafeLauncherUi> as hyper_os_flutter_backend::flutter_scene::FlutterScene>::on_motion_event"
LAUNCHER_MOTION = "<engine_platform::embedding::scene::PlatformScene<app_launcher::launcher::components::ui::launcher_ui::LauncherUi> as hyper_os_flutter_backend::flutter_scene::FlutterScene>::on_motion_event"
MOTION_DELEGATE = "<engine_platform::embedding::scene::SceneDelegate>::on_motion_event"
MOTION_ACCESSIBILITY = "<engine_platform::plugin::accessibility::accessibility_plugin::AccessibilityPlugin>::on_motion_event"
MOTION_CANCEL = "<app_launcher::recents::gesture::gesture_input_monitor::GestureInputMonitor>::cancel_home_gesture_to_engine"
FOCUS_DELEGATE = "<engine_platform::embedding::window::WindowDelegate>::on_focus_changed"
KEY_SCENE = "<engine_platform::embedding::scene::PlatformScene<app_launcher::launcher::components::ui::launcher_ui::LauncherUi> as hyper_os_flutter_backend::flutter_scene::FlutterScene>::on_key_event"
KEY_DELEGATE = "<engine_platform::embedding::scene::SceneDelegate>::on_key_event"
BACK_HELPER = "<app_launcher::recents::gesture::gesture_input_back_helper::GestureInputBackHelper>::"
BACK_GESTURE = "<app_launcher::recents::back_panel::gesture_stub_view_window::GestureStubViewWindow>::handle_back_gesture"
PROLOGUE = (0xd10343ff, 0xa90b7bfd, 0xa90c4ff4, 0x9102c3fd)
GRID_GETTER_PROLOGUE = (0xd10083ff, 0xa9017bfd, 0x910043fd)
MOTION_PROLOGUE = (0xd103c3ff, 0xa90c7bfd, 0xf9006bf5, 0xa90e4ff4, 0x910303fd)
FOCUS_PROLOGUE = (0xd102c3ff, 0xa9057bfd, 0xf90033fb, 0xa90767fa,
                  0xa9085ff8, 0xa90957f6, 0xa90a4ff4, 0x910143fd)
KEY_BACK_PROLOGUE = (0xd10483ff, 0xa90c7bfd, 0xa90d6ffc, 0xa90e67fa,
                     0xa90f5ff8, 0xa91057f6, 0xa9114ff4, 0x910303fd)
REDIRECT_SETTER = "<app_launcher::recents::base_recents_impl::BaseRecentsImpl>::update_window_motion_event_redict"
REDIRECT_PROLOGUE = (0xd10343ff, 0xa9077bfd, 0xa9086ffc, 0xa90967fa,
                     0xa90a5ff8, 0xa90b57f6, 0xa90c4ff4, 0x9101c3fd)
BACK_MOTION_PROLOGUE = (0x6db82beb, 0x6d0123e9, 0xa9027bfd, 0xa9036ffc,
                        0xa90467fa, 0xa9055ff8, 0xa90657f6, 0xa9074ff4)
MOTION_PROLOGUE_803311 = (0xd10283ff, 0xa9077bfd, 0xf90043f5, 0xa9094ff4, 0x9101c3fd)
FOCUS_PROLOGUE_803311 = (0xd10303ff, 0xa9067bfd, 0xa9076ffc, 0xa90867fa,
                         0xa9095ff8, 0xa90a57f6, 0xa90b4ff4, 0x910183fd)
KEY_PROLOGUE_803311 = (0xd10503ff, 0xa90e7bfd, 0xa90f6ffc, 0xa91067fa,
                       0xa9115ff8, 0xa91257f6, 0xa9134ff4, 0x910383fd)
KEY_PROLOGUE_8031029 = (0xd10443ff, 0xa90d7bfd, 0xa90e5ffc, 0xa90f57f6,
                        0xa9104ff4, 0x910343fd, 0xf9404408, 0xaa0203f3)
BACK_PROLOGUE_803311 = (0xd10403ff, 0xa90a7bfd, 0xa90b6ffc, 0xa90c67fa,
                        0xa90d5ff8, 0xa90e57f6, 0xa90f4ff4, 0x910283fd)
BACK_MOTION_PROLOGUE_803311 = (0xfc160fee, 0x6d0133ed, 0x6d022beb, 0x6d0323e9,
                               0xa9047bfd, 0xa9056ffc, 0xa90667fa, 0xa9075ff8)
BASELINES = {
    "7748": {"export": 0x9b750c, "dispatcher": 0x7ee954, "move": 831, "batch": 855,
             "reload": 0x7a35a4, "move_target": 0x87bb20, "batch_target": 0x89bca8,
             "insert": 827, "insert_target": 0x876608, "delete": 818, "delete_target": 0x875bf8,
             "grid_x": 0x6c5a74, "grid_y": 0x6c5b20,
             "grid_x_load": 0xb9458920, "grid_y_load": 0xb9458d20,
             "motion": 0xd37904, "motion_caller": 0x743a80, "motion_caller_v2": 0x743e40,
             "focus": 0x757b34, "key": 0x9736ec, "key_caller": 0x743138,
             "key_caller_v2": 0x743a74, "back": 0x720ffc, "back_call": 0x6fffd4,
             "redirect": 0x6ae0d8, "back_motion": 0x6fe948, "back_motion_size": 0x20ac,
             "invoke_gate_load": 0x560},
    "8565": {"export": 0x9be128, "dispatcher": 0x7f5844, "move": 833, "batch": 857,
             "reload": 0x7aa050, "move_target": 0x881cb8, "batch_target": 0x8a1dd8,
             "grid_x": 0x6c9588, "grid_y": 0x6c9634,
             "grid_x_load": 0xb9486920, "grid_y_load": 0xb9486d20,
             "motion": 0xd40fd8, "motion_caller": 0x75df1c, "motion_caller_v2": 0x75e2dc,
             "focus": 0x772360, "key": 0x97a484, "key_caller": 0x75d5d4,
             "key_caller_v2": 0x75df10, "back": 0x725c54, "back_call": 0x7050c8,
             "redirect": 0x6b1978, "back_motion": 0x7039c0, "back_motion_size": 0x2100,
             "invoke_gate_load": 0x584},
    "8584": {"export": 0x9c4738, "dispatcher": 0x7f9e10, "move": 834, "batch": 858,
             "reload": 0x7ae2a8, "move_target": 0x8874cc, "batch_target": 0x8a75ec,
             "insert": 830, "insert_target": 0x881bc0, "delete": 821, "delete_target": 0x8811b0,
             "grid_x": 0x6cd5d0, "grid_y": 0x6cd67c,
             "grid_x_load": 0xb9479920, "grid_y_load": 0xb9479d20,
             "motion": 0xd47844, "motion_caller": 0x761fdc, "motion_caller_v2": 0x76239c,
             "focus": 0x776420, "key": 0x98058c, "key_caller": 0x761694,
             "key_caller_v2": 0x761fd0, "back": 0x729d14, "back_call": 0x70910c,
             "redirect": 0x6b57f4, "back_motion": 0x707a04, "back_motion_size": 0x2100,
             "invoke_gate_load": 0x584},
    "8593": {"export": 0x9c4f70, "dispatcher": 0x7fa600, "move": 834, "batch": 858,
             "reload": 0x7b02a0, "move_target": 0x887cbc, "batch_target": 0x8a7ddc,
             "insert": 830, "insert_target": 0x8823b0, "delete": 821, "delete_target": 0x8819a0,
             "freeform": 1026, "freeform_target": 0x885e94, "split": 792, "split_target": 0x8a4138,
             "grid_x": 0x6cd790, "grid_y": 0x6cd83c,
             "grid_x_load": 0xb942a920, "grid_y_load": 0xb942ad20,
             "motion": 0xd482e0, "motion_caller": 0x763e44, "motion_caller_v2": 0x764204,
             "motion_v2_call_offset": 0x28,
             "motion_cancel_symbol": "<app_launcher::recents::gesture::gesture_input_monitor::GestureInputMonitor>::give_up_gesture_for_accessibility",
             "motion_cancel_clone_offset": 0xe4,
             "focus": 0x778420, "key": 0x980dc0, "key_caller": 0x7634fc,
             "key_caller_v2": 0x763e38, "back": 0x729ed4, "back_call": 0x7092cc,
             "redirect": 0x6b5c10, "back_motion": 0x707bc4, "back_motion_size": 0x2100,
             "invoke_gate_load": 0x584},
    "9239": {"export": 0x9f67c8, "dispatcher": 0x8202c0, "move": 840, "batch": 864,
             "reload": 0x7d4c68, "move_target": 0x8aec20, "batch_target": 0x8cfbc0,
             "insert": 836, "insert_target": 0x8a9388, "delete": 827, "delete_target": 0x8a898c,
             "freeform": 1033, "freeform_target": 0x8ace20, "split": 798, "split_target": 0x8cbe3c,
             "grid_x": 0x6ed3f4, "grid_y": 0x6ed4a0,
             "grid_x_load": 0xb9453920, "grid_y_load": 0xb9453d20,
             "motion": 0xd84c18, "motion_caller": 0x787c54, "motion_caller_v2": 0x788028,
             "motion_v2_call_offset": 0x28,
             "motion_cancel_symbol": "<app_launcher::recents::gesture::gesture_input_monitor::GestureInputMonitor>::give_up_gesture_for_accessibility",
             "motion_cancel_clone_offset": 0xe4,
             "focus": 0x79c418, "key": 0x9b19a0, "key_caller": 0x78730c,
             "key_caller_v2": 0x787c48, "back": 0x74bb8c, "back_call": 0x72a388,
             "redirect": 0x6d5548, "back_motion": 0x728c5c, "back_motion_size": 0x2124,
             "invoke_gate_load": 0x5ac},
    "9259": {"export": 0x9f7114, "dispatcher": 0x82072c, "move": 840, "batch": 864,
             "reload": 0x7d50d4, "move_target": 0x8af08c, "batch_target": 0x8d002c,
             "insert": 836, "insert_target": 0x8a97f4, "delete": 827, "delete_target": 0x8a8df8,
             "freeform": 1033, "freeform_target": 0x8ad28c, "split": 798, "split_target": 0x8cc2a8,
             "grid_x": 0x6ed5e4, "grid_y": 0x6ed690,
             "grid_x_load": 0xb94eb920, "grid_y_load": 0xb94ebd20,
             "motion": 0xd85564, "motion_caller": 0x787e44, "motion_caller_v2": 0x788218,
             "motion_v2_call_offset": 0x28,
             "motion_cancel_symbol": "<app_launcher::recents::gesture::gesture_input_monitor::GestureInputMonitor>::give_up_gesture_for_accessibility",
             "motion_cancel_clone_offset": 0xe4,
             "focus": 0x79c608, "key": 0x9b238c, "key_caller": 0x7874fc,
             "key_caller_v2": 0x787e38, "back": 0x74cac4, "back_call": 0x72a578,
             "redirect": 0x6d5738, "back_motion": 0x728e4c, "back_motion_size": 0x2124,
             "invoke_gate_load": 0x5ac},
    "803311": {"export": 0xa24d7c, "dispatcher": 0x844a30, "move": 851, "batch": 875,
               "reload": 0x7f7de4, "move_target": 0x8d6624, "batch_target": 0x8f7cc8,
               "insert": 847, "insert_target": 0x8d0d8c, "delete": 838, "delete_target": 0x8d0390,
               "freeform": 1054, "freeform_target": 0x8d4824, "split": 809, "split_target": 0x8f3f44,
               "grid_x": 0x705a54, "grid_y": 0x705b00,
               "grid_x_load": 0xb946b120, "grid_y_load": 0xb946b520,
               "motion": 0xdb7310, "motion_caller": 0x78ee80, "motion_caller_v2": 0x78f24c,
               "motion_v2_call_offset": 0x24,
               "motion_cancel_symbol": "<app_launcher::recents::gesture::gesture_input_monitor::GestureInputMonitor>::give_up_gesture_for_accessibility",
               "motion_cancel_clone_offset": 0xe4,
               "focus": 0x7a859c, "key": 0x9df838, "key_caller": 0x78e4c4,
               "key_caller_v2": 0x78ee7c, "key_delegate_arg": True,
               "back": 0x7636a4, "back_call": 0x7443e8,
               "redirect": 0x6edadc, "back_motion": 0x742540, "back_motion_size": 0x2248,
               "invoke_gate_load": 0x5b0},
    "8031029": {"export": 0xa55da8, "dispatcher": 0x86e2d8, "move": 851, "batch": 876,
                "reload": 0x820438, "move_target": 0x9006b0, "batch_target": 0x9220ec,
                "insert": 847, "insert_target": 0x8fae00, "delete": 838, "delete_target": 0x8fa404,
                "freeform": 1056, "freeform_target": 0x8fe8a0, "split": 809, "split_target": 0x91e358,
                "grid_x": 0x729510, "grid_y": 0x7295bc,
                "grid_x_load": 0xb94ca120, "grid_y_load": 0xb94ca520,
                "motion": 0xa167c4, "motion_caller": 0x7cc7a4, "motion_caller_v2": 0x7ccb70,
                "motion_cancel_symbol": "<app_launcher::recents::gesture::gesture_input_monitor::GestureInputMonitor>::give_up_gesture_for_accessibility",
                "motion_cancel_clone_offset": 0xe4, "launcher_motion": True,
                "focus": 0x7e5e14, "key": 0xa15f68, "key_caller": 0x7cbdd8,
                "key_caller_v2": 0x7cc79c, "key_delegate_arg": True, "key_to_dart": True,
                "back": 0x78ad28, "back_call": 0x76b61c, "back_adapter": 0x7ea068, "back_adapter_v2": 0x9ef1c0,
                "redirect": 0x7111dc, "back_motion": 0x7697c8, "back_motion_size": 0x2200,
                "invoke_gate_load": 0x5c4},
    "8031383": {"export": 0xa786e4, "dispatcher": 0x8887e0, "move": 871, "batch": 898,
                "reload": 0x83a554, "move_target": 0x91f3e4, "batch_target": 0x9414ec,
                "insert": 867, "insert_target": 0x91981c, "delete": 858, "delete_target": 0x918e20,
                "freeform": 1080, "freeform_target": 0x91d2bc, "split": 829, "split_target": 0x93d750,
                "grid_x": 0x73f76c, "grid_y": 0x73f818,
                "grid_x_load": 0xb9496120, "grid_y_load": 0xb9496520,
                "motion": 0xa38f40, "motion_caller": 0x7e3374, "motion_caller_v2": 0x7e3740,
                "motion_cancel_symbol": "<app_launcher::recents::gesture::gesture_input_monitor::GestureInputMonitor>::give_up_gesture_for_accessibility",
                "motion_cancel_clone_offset": 0xe4, "launcher_motion": True,
                "focus": 0x7fc9e0, "key": 0xa386e4, "key_caller": 0x7e29a8,
                "key_caller_v2": 0x7e336c, "key_delegate_arg": True, "key_to_dart": True,
                "back": 0x7a2d34, "back_call": 0x783490, "back_adapter": 0x800c34, "back_adapter_v2": 0xa1219c,
                "redirect": 0x726a80, "back_motion": 0x7813f0, "back_motion_size": 0x23fc,
                "invoke_gate_load": 0x5c0},
}


def verify_lifecycle_contract(elf, symbols, baseline):
    new_layout = baseline.get("key_delegate_arg", False)
    focus_prologue = FOCUS_PROLOGUE_803311 if new_layout else FOCUS_PROLOGUE
    key_prologue = KEY_PROLOGUE_803311 if new_layout else KEY_BACK_PROLOGUE
    if baseline.get("key_to_dart"):
        key_prologue = KEY_PROLOGUE_8031029
    back_prologue = BACK_PROLOGUE_803311 if new_layout else KEY_BACK_PROLOGUE
    back_motion_prologue = BACK_MOTION_PROLOGUE_803311 if new_layout else BACK_MOTION_PROLOGUE
    focus_names = [name for name in symbols
                   if name.startswith("<hyper_os_ui::window::dyn_window_api::UiWindow_trait::UiWindow_MV<")
                   and "PlatformWindow<app_launcher::launcher::components::ui::launcher_ui::MainUiWindow>" in name
                   and name.endswith(">::on_window_focus_changed")]
    require(len(focus_names) == 1, "No unique MainUiWindow focus entry")
    focus, size = symbol(symbols, focus_names[0])
    require((focus, size) == (baseline["focus"], 0x83c if new_layout else 0x7f4),
            "MainUiWindow focus entry differs from baseline")
    require(elf.words(focus, 8) == focus_prologue, "MainUiWindow focus prologue differs from baseline")
    require(elf.words(focus + 0x24, 2) == ((0x390033e1, 0x2a0103f4) if new_layout else (0x390013e1, 0x2a0103f3))
            and elf.words(focus + 0x30, 1) == ((0xaa0003f3,) if new_layout else (0xaa0003f4,)),
            "MainUiWindow focus must preserve bool w1 and window x0")
    require(elf.words(focus + 0xb0, 2) == ((0x910042a0, 0x2a1403e1) if new_layout else (0x91008280, 0x2a1303e1))
            and branch_target(focus + 0xb8, elf.words(focus + 0xb8, 1)[0], True)
            == symbol(symbols, FOCUS_DELEGATE)[0]
            and elf.words(focus + (0xd8 if new_layout else 0xbc), 1)
            == ((0x36000894,) if new_layout else (0x36000893,)),
            "MainUiWindow no longer forwards focus w1 or branches on its boolean value")
    if new_layout:
        require(elf.words(focus + 0x3c, 1) == (0xf9401e75,)
                and elf.words(focus + 0xac, 1) == (0xf9401e75,),
                "MainUiWindow focus must resolve the window delegate Arc at window +0x38")
    focus_return = (0xa94b4ff4, 0xa94a57f6, 0xa9495ff8, 0xa94867fa,
                    0xa9476ffc, 0xa9467bfd, 0x910303ff, 0xd65f03c0) if new_layout else (
        0xa94a4ff4, 0xf94033fb, 0xa94957f6, 0xa9485ff8,
        0xa94767fa, 0xa9457bfd, 0x9102c3ff, 0xd65f03c0)
    require(elf.words(focus + (0x700 if new_layout else 0x6d0), 8) == focus_return,
            "MainUiWindow focus return path changed")

    key, size = symbol(symbols, KEY_SCENE)
    imports = elf.plt_imports()
    if baseline.get("key_to_dart"):
        key_callers, key_imports = verify_key_8031029(elf, symbols, baseline, key, size, imports)
    else:
        key_callers, key_imports = verify_legacy_key(elf, symbols, baseline, key, size, imports,
                                                     new_layout, key_prologue)
    back, size = symbol(symbols, BACK_HELPER + "on_back_invoke")
    require((back, size) == (baseline["back"], 0x4e8 if new_layout else 0x5c4),
            "Back invocation entry differs from baseline")
    require(elf.words(back, 8) == back_prologue
            and elf.words(back + 0x20, 1) == ((0xaa0003f8,) if new_layout else (0xaa0003fa,)),
            "Back invocation prologue or helper x0 preservation changed")
    caller = symbol(symbols, BACK_GESTURE)
    require(caller == (baseline["back_motion"], baseline["back_motion_size"])
            and elf.words(caller[0], 8) == back_motion_prologue
            and elf.words(caller[0] + baseline["invoke_gate_load"], 1) == (0xf9406288,)
            and elf.words(caller[0] + baseline["invoke_gate_load"] + 8, 1) == (0x39404108,),
            "Back recognizer or its Arc window +0xc0 / Cell +0x10 invoke gate changed")
    calls = [call for call, target in direct_calls(elf, caller) if target == back]
    require(calls == [baseline["back_call"]]
            and elf.words(calls[0] - 4, 1) == ((0x91030260,) if new_layout else (0xf9406660,)),
            "Committed back gesture must pass its window helper x0 to on_back_invoke")
    callback_call = back + (0xfc if new_layout else 0xf8)
    require(elf.words(callback_call - 4, 1) == (0xaa1a03e0,)
            and branch_target(callback_call, elf.words(callback_call, 1)[0], True)
            == symbol(symbols, BACK_HELPER + "get_on_back_invoked_callback")[0],
            "Back invocation no longer resolves its callback from helper x0")
    if new_layout:
        require(elf.words(back + 0xf4, 1) == ((0xf940171a,) if baseline.get("back_adapter_v2") else (0xf940071a,)),
                "Embedded back helper navigation field changed")
        verify_back_window(elf, symbols, caller[0], baseline)
    back_imports = {}
    for name, offset in (("IOnBackInvokedCallback_on_back_invoked", 0x120 if new_layout else 0x124),
                         ("IOnBackInvokedCallback_drop", 0x2ec if new_layout else 0x41c)):
        call = back + offset
        target = branch_target(call, elf.words(call, 1)[0], True)
        require(import_at_plt(elf, imports, target) == name, "Back callback dispatch/cleanup changed: " + name)
        back_imports[name] = {"call": hex(call), "plt": hex(target)}
    require(elf.words(back + (0x420 if new_layout else 0x538), 8) == ((
        0xa94f4ff4, 0xa94e57f6, 0xa94d5ff8, 0xa94c67fa,
        0xa94b6ffc, 0xa94a7bfd, 0x910403ff, 0xd65f03c0) if new_layout else (
        0xa9514ff4, 0xa95057f6, 0xa94f5ff8, 0xa94e67fa,
        0xa94d6ffc, 0xa94c7bfd, 0x910483ff, 0xd65f03c0)),
        "Back invocation return path changed")
    redirect, size = symbol(symbols, REDIRECT_SETTER)
    require((redirect, size) == (baseline["redirect"], 0x15c)
            and elf.words(redirect, 8) == REDIRECT_PROLOGUE,
            "Native edge redirect setter differs from baseline")
    require(elf.words(redirect + 0x28, 1) == (0x2a0003f3,)
            and elf.words(redirect + 0x94, 4) == (0xf9404008, 0x390093f3, 0xaa0003f5, 0x39404109)
            and elf.words(redirect + 0x104, 1) == (0x39004113,),
            "Redirect setter must preserve bool w0 in w19 and store it in the original window cell")
    return {
        "redirect": {"address": hex(redirect), "symbol": REDIRECT_SETTER, "abi": "void (bool)",
                     "prologue": [f"{word:08x}" for word in REDIRECT_PROLOGUE]},
        "back_motion": {"address": hex(caller[0]), "symbol": BACK_GESTURE,
                        "abi": "void (window*, event*)", "invoke_cell_offset": "0xb0",
                        "cell_value_offset": "0x10"},
        "focus": {"address": hex(focus), "symbol": focus_names[0], "abi": "void (window*, bool)",
                  "focus_register": "w1", "prologue": [f"{word:08x}" for word in focus_prologue]},
        "key": {"address": hex(key), "symbol": KEY_SCENE,
                "abi": "bool (scene*, UiDelegate*, event*)" if new_layout else "bool (scene*, event*)",
                "event_register": "x2" if new_layout else "x1",
                "prologue": [f"{word:08x}" for word in key_prologue],
                "callers": key_callers, "imports": key_imports},
        "back": {"address": hex(back), "symbol": BACK_HELPER + "on_back_invoke", "abi": "void (helper*)",
                 "prologue": [f"{word:08x}" for word in back_prologue], "caller": hex(calls[0]),
                 "imports": back_imports},
    }


def verify_legacy_key(elf, symbols, baseline, key, size, imports, new_layout, key_prologue):
    require((key, size) == (baseline["key"], 0x6a8 if new_layout else 0x5f4),
            "LauncherUi key entry differs from baseline")
    require(elf.words(key, 8) == key_prologue, "LauncherUi key prologue differs from baseline")
    require(elf.words(key + 0x24, 2) == ((0xaa0203f4, 0xaa0103f5) if new_layout else (0xaa0103f3, 0xaa0003f5)),
            "LauncherUi key must preserve event x2 / delegate x1 (803311) or event x1 / scene x0")
    if new_layout:
        require(elf.words(key + 0x30, 1) == (0xaa0003f6,),
                "LauncherUi three-argument key entry must preserve scene x0")
        require(elf.words(key + 0x114, 1) == (0xf94002b5,)
                and elf.words(key + 0x124, 1) == (0xaa1503e1,)
                and branch_target(key + 0x134, elf.words(key + 0x134, 1)[0], True)
                == symbol(symbols, "<hyper_os_ui::scene::ui_delegate::UiDelegate>::finish")[0],
                "LauncherUi key delegate x1 must remain a live UiDelegate reference")
    key_callers = {}
    for suffix, size in (("", 0x24 if new_layout else 0x2c), ("_v2", 4 if new_layout else 0xc)):
        names = [name for name in symbols
                 if name.startswith("<hyper_os_ui::scene::ffi::FfiUi_trait::FfiUi_MV<")
                 and "PlatformScene<app_launcher::launcher::components::ui::launcher_ui::LauncherUi>" in name
                 and name.endswith(">::on_key_event" + suffix)]
        require(len(names) == 1, "No unique LauncherUi key caller" + suffix)
        caller, caller_size = symbol(symbols, names[0])
        require((caller, caller_size) == (baseline["key_caller" + suffix], size),
                "LauncherUi key caller differs from baseline")
        if new_layout:
            if suffix:
                require(branch_target(caller, elf.words(caller, 1)[0]) == key,
                        "LauncherUi key v2 must tail-call with scene x0, delegate x1 and event x2 unchanged")
            else:
                require(elf.words(caller, 4) == (0xa9be7bfd, 0xf9000bf3, 0x910003fd, 0xaa0203f3)
                        and branch_target(caller + 0x10, elf.words(caller + 0x10, 1)[0], True) == key,
                        "LauncherUi key caller must preserve scene x0, delegate x1 and event x2")
        elif suffix:
            require(elf.words(caller, 2) == (0xaa0203e1, 0x91008000)
                    and branch_target(caller + 8, elf.words(caller + 8, 1)[0]) == key,
                    "LauncherUi key v2 must tail-call the shared entry with event x2 in x1")
        else:
            require(elf.words(caller + 0xc, 3) == (0x91008000, 0xaa0203e1, 0xaa0203f3)
                    and branch_target(caller + 0x18, elf.words(caller + 0x18, 1)[0], True) == key,
                    "LauncherUi key caller must forward event x2 into shared entry x1")
        key_callers["on_key_event" + suffix] = hex(caller)
    key_imports = {}
    getters = (("input_KeyEvent_getKeyCode", 0x234, (0x2a0003f5, 0xb90057e0)),
               ("input_KeyEvent_getAction", 0x244, (0x2a0003fc, 0xb9005be0))) if new_layout else (
              ("input_KeyEvent_getKeyCode", 0x184, (0x2a0003f5, 0xb90033e0)),
              ("input_KeyEvent_getAction", 0x194, (0x2a0003fc, 0xb90037e0)))
    for name, offset, result in getters:
        call = key + offset
        target = branch_target(call, elf.words(call, 1)[0], True)
        require(elf.words(call - 4, 1) == ((0xaa1403e0,) if new_layout else (0xaa1303e0,))
                and import_at_plt(elf, imports, target) == name
                and elf.words(call + 4, 2) == result,
                "Key getter must receive event x0 and return an i32 in w0: " + name)
        key_imports[name] = {"call": hex(call), "plt": hex(target), "abi": "i32 (event*)"}
    require(elf.words(key + (0x308 if new_layout else 0x258), 1) == (0x710012bf,),
            "LauncherUi no longer checks BACK key code 4")
    handled = key + (0x224 if new_layout else 0x174)
    key_return = key + (0x608 if new_layout else 0x554)
    require(elf.words(handled, 1) == (0x52800020,)
            and branch_target(handled + 4, elf.words(handled + 4, 1)[0]) == key_return,
            "LauncherUi handled-key path no longer returns true in w0")
    key_forward = key + (0x5f8 if new_layout else 0x548)
    require(elf.words(key_forward, 2) == ((0x910042c0, 0xaa1403e1) if new_layout else (0x910042c0, 0xaa1303e1))
            and branch_target(key_return - 4, elf.words(key_return - 4, 1)[0], True)
            == symbol(symbols, KEY_DELEGATE)[0]
            and elf.words(key_return, 8) == ((
                0xa9534ff4, 0xa95257f6, 0xa9515ff8, 0xa95067fa,
                0xa94f6ffc, 0xa94e7bfd, 0x910503ff, 0xd65f03c0) if new_layout else (
                0xa9514ff4, 0xa95057f6, 0xa94f5ff8, 0xa94e67fa,
                0xa94d6ffc, 0xa94c7bfd, 0x910483ff, 0xd65f03c0)),
            "LauncherUi no longer returns the SceneDelegate boolean unchanged")
    if new_layout:
        require(elf.words(key_forward + 8, 1) == (0x52800022,),
                "LauncherUi key must forward the new delegate flag as true in w2")
    return key_callers, key_imports


def verify_key_8031029(elf, symbols, baseline, key, size, imports):
    require((key, size) == (baseline["key"], 0x2ac) and elf.words(key, 8) == KEY_PROLOGUE_8031029
            and elf.words(key + 0x20, 2) == (0xaa0003f5, 0xaa0103f6),
            "LauncherUi must preserve scene x0, delegate x1 and event x2")
    callers = {}
    for suffix, length, offset in (("", 0x28, 0x14), ("_v2", 8, 4)):
        names = [name for name in symbols
                 if name.startswith("<hyper_os_ui::scene::ffi::FfiUi_trait::FfiUi_MV<")
                 and "PlatformScene<app_launcher::launcher::components::ui::launcher_ui::LauncherUi>" in name
                 and name.endswith(">::on_key_event" + suffix)]
        require(len(names) == 1, "No unique LauncherUi key caller" + suffix)
        caller, size = symbol(symbols, names[0])
        require((caller, size) == (baseline["key_caller" + suffix], length)
                and elf.words(caller, offset // 4) == ((0xf9400021,) if suffix else
                     (0xa9be7bfd, 0xf9000bf3, 0x910003fd, 0xf9400021, 0xaa0203f3))
                and branch_target(caller + offset, elf.words(caller + offset, 1)[0], not suffix) == key,
                "LauncherUi key adapter must load the delegate and preserve x0 and x2")
        callers["on_key_event" + suffix] = hex(caller)
    dispatch = symbol(symbols, "<app_launcher::launcher::components::ui::launcher_ui::LauncherUi>::dispatch_key_event_to_dart")[0]
    require(elf.words(key + 0x5c, 1) == (0xaa1603e1,)
            and branch_target(key + 0x6c, elf.words(key + 0x6c, 1)[0], True)
            == symbol(symbols, "<hyper_os_ui::scene::ui_delegate::UiDelegate>::finish")[0]
            and elf.words(key + 0x100, 1) == (0xaa1303e1,)
            and branch_target(key + 0x108, elf.words(key + 0x108, 1)[0], True) == dispatch
            and elf.words(key + 0x10c, 1) == (0x36000940,)
            and elf.words(key + 0x218, 1) == (0x52800020,)
            and elf.words(key + 0x230, 1) == (0xd65f03c0,)
            and elf.words(key + 0x248, 4) == (0x910042a0, 0xaa1303e1, 0x52800022, 0xaa1f03e3)
            and branch_target(key + 0x26c, elf.words(key + 0x26c, 1)[0]) == symbol(symbols, KEY_DELEGATE)[0],
            "LauncherUi key delegate, Dart dispatch or boolean return path changed")
    getters = {}
    for name, offset in (("input_KeyEvent_getKeyCode", 0x140), ("input_KeyEvent_getAction", 0x14c)):
        call = key + offset
        target = branch_target(call, elf.words(call, 1)[0], True)
        require(elf.words(call - 4, 1) == (0xaa1303e0,) and import_at_plt(elf, imports, target) == name,
                "Key getter no longer receives the event in x0: " + name)
        getters[name] = {"call": hex(call), "plt": hex(target), "abi": "i32 (event*)"}
    return callers, getters


def verify_back_window(elf, symbols, gesture, baseline):
    v2 = baseline.get("back_adapter_v2")
    manager_call = gesture + (0x4d8 if v2 else 0x4cc)
    window_type = "app_launcher::recents::back_panel::gesture_stub_view_window::GestureStubViewWindow"
    manager = symbol(symbols, "<app_launcher::recents::back_panel::gesture_stub_view_manager::GestureStubViewWindowManager>::get_gesture_stub_view_window_by_pos")[0]
    require(elf.words(gesture + 0x40, 2) == (0xaa0003f3, 0xaa0103f5)
            and branch_target(manager_call, elf.words(manager_call, 1)[0], True) == manager
            and elf.words(manager_call + 12, 1) == (0xaa0003f4,),
            "Back recognizer must preserve window/event and load its manager-owned Arc")
    require(elf.words(manager + 0xe0, 5) == (0xf85f81b4, 0xc85f7e88, 0x91000509, 0xc80a7e89, 0x35ffffaa)
            and elf.words(manager + 0x118, 1) == (0xaa1403e0,),
            "Back window manager must return the cloned Arc allocation pointer")
    drop = symbol(symbols, "<alloc::sync::Arc<" + window_type + ">>::drop_slow")[0]
    require(elf.words(drop + 0x10, 1) == (0x91004000,)
            and branch_target(drop + 0x14, elf.words(drop + 0x14, 1)[0], True)
            == symbol(symbols, "core::ptr::drop_glue::<" + window_type + ">")[0],
            "Back window data must start at Arc allocation +0x10, keeping the gate at data +0xb0")
    names = [name for name in symbols
             if name.startswith("<hyper_os_ui::window::dyn_window_api::UiWindow_trait::UiWindow_MV<")
             and window_type in name and name.endswith(">::on_window_motion_event")]
    require(len(names) == 1, "No unique back window motion adapter")
    adapter, size = symbol(symbols, names[0])
    if v2:
        require((adapter, size) == (baseline["back_adapter"], 0x24)
                and elf.words(adapter + 0xc, 1) == (0xaa0103f3,)
                and branch_target(adapter + 0x10, elf.words(adapter + 0x10, 1)[0], True) == v2,
                "Back motion adapter no longer delegates to v2")
        adapter, size = symbol(symbols, "<" + window_type
                               + " as hyper_os_ui::window::dyn_window_api::UiWindow_trait::UiWindow>::on_window_motion_event_v2")
    call = adapter + (0xd84 if v2 else 0xdb4)
    require((adapter, size) == ((v2, 0xfb8) if v2 else (0x7ac7f8, 0xff0))
            and elf.words(adapter + 0x24, 3) == (0xaa0003f4, 0xaa0103e0, 0xaa0103f3)
            and elf.words(call - 8, 2) == (0xaa1403e0, 0xaa1303e1)
            and branch_target(call, elf.words(call, 1)[0], True) == gesture,
            "Back motion adapter must pass the original window data and event unchanged")


def verify_motion_contract(elf, symbols, baseline):
    new_layout = baseline.get("key_delegate_arg", False)
    prologue = MOTION_PROLOGUE_803311 if new_layout else MOTION_PROLOGUE
    separate = baseline.get("launcher_motion")
    scene = LAUNCHER_MOTION if separate else MOTION_SCENE
    address, size = symbol(symbols, scene)
    require((address, size) == (baseline["motion"], 0x228 if separate else 0x174 if new_layout else 0x1fc),
            "Shared scene motion entry differs from baseline")
    require(elf.words(address, 5) == prologue, "Shared scene motion prologue differs from baseline")
    if not separate:
        require(elf.words(address + 0x18, 2) == (0xaa0103f3, 0xaa0003f4),
                "Shared scene motion must preserve event x1 and scene x0")
    imports = elf.plt_imports()
    if separate:
        require(elf.words(address + 0x14, 3) == (0xaa0003f4, 0xaa0103e0, 0xaa0103f3),
                "LauncherUi motion must pass event x1 to the action getter")
        action_call = address + 0x20
    elif new_layout:
        log_motion = symbol(symbols, "engine_platform::common::log_motion_event")[0]
        require(elf.words(address + 0x4c, 1) == (0xaa1303e1,)
                and branch_target(address + 0x58, elf.words(address + 0x58, 1)[0], True) == log_motion
                and elf.words(log_motion + 0x24, 2) == (0xaa0103e0, 0xaa0103f4),
                "Shared scene motion logger must receive the original event in x1")
        action_call = log_motion + 0x2c
    else:
        require(elf.words(address + 0x58, 1) == (0xaa1303e0,), "Motion action query no longer receives event x1")
        action_call = address + 0x5c
    action_plt = branch_target(action_call, elf.words(action_call, 1)[0], True)
    require(import_at_plt(elf, imports, action_plt) == "input_MotionEvent_getActionMasked",
            "Shared scene no longer queries the event action")
    delegate = symbol(symbols, MOTION_DELEGATE)[0]
    forward = address + (0x1b4 if separate else 0x110 if new_layout else 0x198)
    require(elf.words(forward, 2) == (0x91004280, 0xaa1303e1)
            and branch_target(forward + 8, elf.words(forward + 8, 1)[0], True) == delegate,
            "Shared scene no longer forwards the event to SceneDelegate in x1")
    require(elf.words(forward + 12, 5) == ((0xa9494ff4, 0xf94043f5, 0xa9477bfd, 0x910283ff, 0xd65f03c0)
            if new_layout else (0xa94e4ff4, 0xf9406bf5, 0xa94c7bfd, 0x9103c3ff, 0xd65f03c0)),
            "Shared scene return path changed")
    accessibility = symbol(symbols, MOTION_ACCESSIBILITY)[0]
    require(elf.words(delegate + 0x18, 1) == (0xaa0103f4,)
            and elf.words(delegate + 0x44, 1) == (0xaa1403e2,)
            and branch_target(delegate + 0x54, elf.words(delegate + 0x54, 1)[0]) == accessibility,
            "SceneDelegate no longer forwards its event to AccessibilityPlugin")
    callers = {}
    for suffix, call_offset in (("", 0x18 if new_layout else 0x1c),
                                ("_v2", baseline.get("motion_v2_call_offset", 0x24))):
        matches = [name for name in symbols
                   if name.startswith("<hyper_os_ui::scene::ffi::FfiUi_trait::FfiUi_MV<")
                   and "PlatformScene<app_launcher::launcher::components::ui::launcher_ui::LauncherUi>" in name
                   and name.endswith(">::on_motion_event" + suffix)]
        require(len(matches) == 1, "No unique LauncherUi motion caller" + suffix)
        caller, caller_size = symbol(symbols, matches[0])
        require(caller == baseline["motion_caller" + suffix], "LauncherUi motion caller differs from baseline")
        if new_layout:
            wrapper_prologue = (0xd101c3ff, 0xa9037bfd, 0xa9045ff8, 0xa90557f6, 0xa9064ff4, 0x9100c3fd) if suffix else (
                0xa9be7bfd, 0xa9014ff4, 0x910003fd)
            require(caller_size == (0x304 if suffix else 0x64)
                    and elf.words(caller, len(wrapper_prologue)) == wrapper_prologue,
                    "LauncherUi motion wrapper must pass the unadjusted scene x0")
        arguments = (0xaa0203e1, 0xaa0203f3, 0xaa0003f4) if new_layout else (
            0xaa0003f4, 0x91008000, 0xaa0203e1, 0xaa0203f3)
        require(elf.words(caller + call_offset - len(arguments) * 4, len(arguments)) == arguments
                and branch_target(caller + call_offset, elf.words(caller + call_offset, 1)[0], True) == address,
                "LauncherUi caller no longer forwards its event x2 into shared entry x1")
        callers["on_motion_event" + suffix] = {"address": hex(caller), "call": hex(caller + call_offset)}
    cancel = symbol(symbols, baseline.get("motion_cancel_symbol", MOTION_CANCEL))[0]
    clone_call = cancel + baseline.get("motion_cancel_clone_offset", 0x3c)
    require(elf.words(clone_call + 4, 2) == (0x52800061, 0xaa0003f6),
            "Motion clone/setAction call no longer forwards the clone result and i32 action")
    import_calls = {
        "input_MotionEvent_clone": (clone_call, True, "void* (void*)"),
        "input_MotionEvent_setAction": (clone_call + 12, True, "void (void*, i32)"),
        "input_MotionEvent_drop": (baseline["motion_caller"] + (0x50 if new_layout else 0x54), False, "void (void*)"),
    }
    import_evidence = {}
    for name, (call, link, abi) in import_calls.items():
        target = branch_target(call, elf.words(call, 1)[0], link)
        require(import_at_plt(elf, imports, target) == name, "Missing or changed motion import: " + name)
        import_evidence[name] = {"call": hex(call), "plt": hex(target), "abi": abi}
    return {"address": hex(address), "symbol": scene, "abi": "void (scene*, event*)",
            "event_register": "x1", "prologue": [f"{word:08x}" for word in prologue],
            "callers": callers, "delegate": hex(delegate), "accessibility": hex(accessibility),
            "action_query": {"call": hex(action_call), "plt": hex(action_plt)},
            "imports": import_evidence}


def verify_semantics_contract(launcher, symbols, engine):
    table, size = engine.exported_object("HYPER_FLUTTER_INTERFACE")
    require((table, size) == (0x10c1b40, 0x268)
            and engine.virtual_bytes(table, 8) == struct.pack("<Q", size),
            "7748 Flutter interface must be the 0x268-byte structure, not a pointer export")
    entries = {"destroy": (0x48, 0x66a5d0), "features": (0x90, 0x66ba80),
               "enabled": (0xf0, 0x66db90), "disabled": (0xf8, 0x66dc58),
               "high_contrast": (0x158, 0x66e548)}
    for name, (slot, address) in entries.items():
        require(engine.virtual_bytes(table + slot, 8) == struct.pack("<Q", address),
                "7748 Flutter interface slot changed: " + name)
        engine.virtual_bytes(address, 4, executable=True)
    prologue = (0xd10543ff, 0xf9009bfd, 0xa9144ffe, 0xb00055e8, 0xaa0003f3)
    for name, bool_word, text in (("enabled", 0x52800021, 0xf25bb),
                                  ("disabled", 0x2a1f03e1, 0xf24fa)):
        address = entries[name][1]
        require(engine.words(address, 5) == prologue,
                "7748 semantics prologue changed: " + name)
        require(engine.words(address + 0x58, 5) == (
            0xf9433e61, 0x3dc19e60, 0x3d8003e0, 0xb4000061, 0x52800020)
                and branch_target(address + 0x6c, engine.words(address + 0x6c, 1)[0], True) == 0x639980,
            "7748 semantics must retain holder +0x670/+0x678: " + name)
        require(engine.words(address + 0x70, 7) == (
            0x3dc003e0, bool_word, 0x9e660008, 0xf9400500,
            0xf9400008, 0xf9403108, 0xd63f0100),
            "7748 semantics must pass bool and live delegate to vtable +0x60: " + name)
        label = ("shell_holder_on_accessibility_" + name).encode("ascii") + b"\x00"
        require(engine.virtual_bytes(text, len(label)) == label,
                "7748 semantics log identity changed: " + name)
        log_address = engine.words(address + 0x3c, 2)
        require(log_address[1] & 0xffc003ff == 0x91000021
                and relative_address(address + 0x3c, log_address[0], 1, True)
                + ((log_address[1] >> 10) & 0xfff) == text,
                "7748 semantics entry no longer references its log identity: " + name)
    require(engine.words(entries["destroy"][1], 5) == (
        0xd10583ff, 0xa9137bfd, 0xa91457f6, 0xa9154ff4, 0xd53bd055),
        "7748 holder destroy prologue changed")

    require(engine.virtual_bytes(0x10fbbe8 + 0x60, 8) == struct.pack("<Q", 0xdaf54c)
            and engine.words(0xdaf570, 1) == (0xf9404c13,),
            "7748 Shell semantics target must use its runner at +0x98")
    require(engine.words(0xdaf564, 1) == (0x12000036,)
            and engine.words(0xdaf584, 4) == (0xf943c288, 0x911f2109, 0xf943e901, 0x3dc00120)
            and engine.words(0xdaf5ac, 7) == (
                0x3dc003e0, 0xb0001a68, 0x9135a108, 0xf9000008,
                0xaa0003f4, 0x3c808000, 0x39008016)
            and engine.virtual_bytes(0x10fcd68 + 0x30, 8) == struct.pack("<Q", 0xdbc4a4),
            "7748 semantics task must capture the Engine weak reference and bool")
    require(engine.words(0xdaf5d8, 8) == (
        0xf9400268, 0xf9401508, 0xd63f0100, 0x360002a0,
        0xf9400288, 0xaa1403e0, 0xf9401908, 0xd63f0100)
            and engine.words(0xdaf638, 6) == (
                0xf9400268, 0x910043e1, 0xaa1303e0, 0x910043f6, 0xf9400108, 0xd63f0100),
            "7748 semantics runner must retain immediate and posted task paths")
    require(engine.words(0xdbc4b0, 5) == (
        0xf9400808, 0xb40006e8, 0x39402108, 0x7100051f, 0x54000681)
            and engine.words(0xdbc4c4, 5) == (
                0xf9400408, 0xf9434515, 0x39408008, 0xf940aeb3, 0x3904c2a8)
            and engine.words(0xdbc578, 2) == (0x3944c2a1, 0xaa1403e0)
            and branch_target(0xdbc58c, engine.words(0xdbc58c, 1)[0]) == 0xe26b38,
            "7748 semantics task must check weak lifetime before setting RuntimeController bool")
    require(engine.virtual_bytes(0xf26b2, 24) == b"_updateSemanticsEnabled\x00"
            and engine.words(0xe95474, 2) == (0xb0ff92e0, 0x911ac800)
            and engine.words(0xe95494, 1) == (0x9103e360,)
            and branch_target(0xe95498, engine.words(0xe95498, 1)[0], True) == 0xdd11d0
            and engine.words(0xdd12d0, 1) == (0xf9000a60,)
            and engine.words(0xe26c4c, 1) == (0xf9408700,),
            "7748 Dart dispatch must resolve the _updateSemanticsEnabled persistent handle")

    adapters = [name for name in symbols
                if name.startswith("<hyper_os_accessibility::accessibility_manager::AccessibilityNodeProvider_trait::AccessibilityNodeProvider_MV<")
                and "AccessibilityNodeProviderImpl" in name
                and name.endswith(">::create_accessibility_node_info")]
    require(len(adapters) == 1 and symbol(symbols, adapters[0]) == (0xa3c3d8, 0x1c),
            "No exact 7748 provider adapter baseline")
    require(launcher.words(0xa3c3d8, 3) == (0xa9bf7bfd, 0x910003fd, 0xf9400000)
            and branch_target(0xa3c3e4, launcher.words(0xa3c3e4, 1)[0], True) == 0xa3d70c,
            "7748 provider adapter must dereference its argument to a live bridge Arc")
    require(launcher.words(0xa4078c, 4) == (0xf94016a8, 0xf94046b7, 0xa9415bf5, 0xf9400918)
            and launcher.words(0xa407b8, 1) == (0xf9401f00,),
            "7748 bridge/GroupedEngine/inner/holder pointer chain changed")
    require(launcher.words(0xa3bcd4, 8) == (
        0xf9401e68, 0xc85f7d09, 0xf1000529, 0xc80afd09,
        0x35ffffaa, 0x54000081, 0xd50339bf, 0xf9401e60)
            and branch_target(0xa3bcf4, launcher.words(0xa3bcf4, 1)[0], True) == 0xb8e4a0,
            "7748 bridge must own the GroupedEngine strong Arc at allocation +0x38")
    require(launcher.words(0xb8e6f0, 3) == (0xf9401e60, 0xf9438908, 0xd63f0100),
            "7748 GroupedEngineInner must destroy its holder from +0x38")
    return {"sha256": hashlib.sha256(engine.data).hexdigest(),
            "interface": hex(table), "interface_size": hex(size),
            "entries": {name: {"slot": hex(slot), "address": hex(address)}
                        for name, (slot, address) in entries.items()},
            "setter_abi": "void (holder*)", "provider_adapter": "0xa3c3d8",
            "bridge_arc_offsets": ["0x38", "0x10", "0x38"],
            "delegate_vtable": "0x10fbbe8", "delegate_target": "0xdaf54c",
            "weak_task": "0xdbc4a4", "dart_callback": "_updateSemanticsEnabled",
            "scope": "7748 static structure only; runtime fingerprints, live callback, holder lifetime and device outcome must also be checked"}


def verify_item_decoder(elf, symbols):
    """Pin the shared ItemInfo layout independently of BL relocations."""
    address, size = symbol(symbols, ITEM_DECODE)
    require(size == 0x4c4, "ItemInfo decoder size changed")
    decode_offsets = {
        "core::option::Option<i64>": (0x2c, 0xb0, 0xbc),
        "core::option::Option<i32>": (0x5c, 0x68, 0x74, 0x80, 0x8c, 0x98, 0xa4, 0xc8, 0xd4,
                                     0x14c, 0x158, 0x164, 0x1dc, 0x20c, 0x218, 0x248, 0x2a0,
                                     0x2d0, 0x2e0, 0x2f0),
        "bool": (0x38, 0xe0, 0x104, 0x128, 0x134, 0x170, 0x194, 0x1b8, 0x1e8,
                 0x224, 0x254, 0x278, 0x2b0, 0x2bc),
        "hyper_api::intent::Intent": (0x48,),
        "alloc::string::String": (0xf0, 0x114, 0x180, 0x1a4, 0x1c8, 0x1f8, 0x234, 0x264),
        "alloc::vec::Vec<u8>": (0x288,),
    }
    expected = sorted((address + offset, symbol(symbols, "<" + kind + DECODE)[0])
                      for kind, offsets in decode_offsets.items() for offset in offsets)
    calls = direct_calls(elf, (address, size))
    require(calls[:-1] == expected and calls[-1][0] == address + 0x310
            and import_at_plt(elf, elf.plt_imports(), calls[-1][1]) == "memcpy",
            "ItemInfo optional-field decoding order or final copy changed")
    words = [0x94000000 if word & 0xfc000000 == 0x94000000 else word
             for word in elf.words(address, size // 4)]
    digest = hashlib.sha256(struct.pack("<" + "I" * len(words), *words)).hexdigest()
    require(digest == "1e6b1502c115190e4cf8a9a959804a542fe03d8002e5cb8fd7be9df916e9ffd6",
            "ItemInfo non-call instructions changed (optional tags, field layout or copy length)")
    boolean = symbol(symbols, "<bool" + DECODE)[0]
    require(elf.words(boolean, 11) == (0xa941240a, 0xaa0003e8, 0xeb09015f, 0x54000109,
            0xf940050a, 0x3869694a, 0x91000529, 0xf9000d09, 0x7100015f, 0x1a9f07e0, 0xd65f03c0),
            "Wire bool must consume one byte and test nonzero")
    for kind, width, bound, advance, load, result in (
            ("i32", 4, 0xf1000d9f, 0x91001129, 0xb86b6940, 0x2a0003e1),
            ("i64", 8, 0xf1001d9f, 0x91002129, 0xf86b6940, 0xaa0003e1)):
        integer = symbol(symbols, "<" + kind + DECODE)[0]
        require(elf.words(integer, 12) == (0xa941240a, 0xaa0003e8, 0xeb09015f, 0x9a89314b,
                0xcb0b014c, bound, 0x540000c9, 0xf940050a, advance, 0xf9000d09, load, 0xd65f03c0),
                f"Wire {kind} must consume {width} little-endian bytes with a bounds check")
        option = symbol(symbols, "<core::option::Option<" + kind + ">" + DECODE)
        require(direct_calls(elf, option) == [(option[0] + 0x10, boolean), (option[0] + 0x1c, integer)]
                and elf.words(option[0] + 0xc, 1) == (0xaa0003f3,)
                and elf.words(option[0] + 0x14, 2) == (0x340000c0, 0xaa1303e0)
                and elf.words(option[0] + 0x20, 2) == (result, 0x52800020),
                "Wire Option must decode its integer only after a true bool tag: " + kind)
    return {"size": hex(size), "normalized_sha256": digest, "decoder_calls": len(expected),
            "option_tag_bytes": 1, "i32_bytes": 4, "i64_bytes": 8,
            "normalization": "Only BL displacement bits are cleared; every call target is checked separately"}


def verify(sample, llvm_nm, profile, batch_op=None, move_op=None, flutter=None):
    require(flutter is None or profile == "7748", "--flutter semantics contract is verified only for profile 7748")
    data = sample.read_bytes()
    elf = Elf64(data)
    debug = elf.debug_data()
    with tempfile.TemporaryDirectory(prefix="actiongrid-contract-") as directory:
        debug_path = Path(directory) / "launcher-debug.elf"
        debug_path.write_bytes(debug)
        symbols = read_symbols(llvm_nm, debug_path)
    exported = symbol(read_symbols(llvm_nm, sample, dynamic=True), "frb_pde_ffi_dispatcher_primary")
    baseline = BASELINES[profile]
    require(exported == (baseline["export"], 4), "Dispatcher export does not match selected baseline")
    dispatcher = branch_target(exported[0], elf.words(exported[0], 1)[0])
    require(dispatcher == baseline["dispatcher"] == symbol(symbols, DISPATCHER_IMPL)[0],
            "Dispatcher export does not branch to its exact implementation symbol")
    table = dispatcher_table(elf, dispatcher)
    operations = {}
    operation_specs = [("batch", WIRE_PREFIX + "update_item_database_batch_impl", batch_op),
                       ("move", WIRE_PREFIX + "move_item_in_database_impl", move_op)]
    for kind in ("insert", "delete"):
        if kind in baseline:
            operation_specs.append((kind, WIRE_PREFIX + kind + "_item_database_impl", None))
    for kind, suffix in (("freeform", "start_free_form_activity_impl"),
                         ("split", "launch_sosc_multi_window_task_impl")):
        if kind in baseline:
            operation_specs.append((kind, RECENTS_WIRE_PREFIX + suffix, None))
    for kind, expected_name, override in operation_specs:
        operation = baseline[kind] if override is None else override
        expected_address = symbol(symbols, expected_name)[0]
        require(expected_address == baseline[kind + "_target"],
                f"{kind} symbol does not match selected baseline")
        stub, target = opcode_target(elf, table, operation)
        actual_names = [name for name, values in symbols.items() if any(value[0] == target for value in values)]
        require(target == expected_address,
                f"Opcode {operation} reaches {target:#x} ({'; '.join(actual_names) or 'unnamed'}); "
                f"expected {expected_name} at {expected_address:#x}")
        operations[kind] = {"opcode": operation, "stub": hex(stub), "target": hex(target),
                            "symbol": expected_name}
    reload_address, _ = symbol(symbols, RELOAD)
    require(reload_address == baseline["reload"], "Reload symbol does not match selected baseline")
    require(elf.words(reload_address, 4) == PROLOGUE, "Reload prologue differs from baseline")
    vector = symbol(symbols, VECTOR_DECODE)
    item = symbol(symbols, ITEM_DECODE)
    item_layout = verify_item_decoder(elf, symbols) if profile in ("9239", "9259", "803311", "8031029", "8031383") else None
    move_calls = direct_calls(elf, symbol(symbols, WIRE_PREFIX + "move_item_in_database_impl"))
    item_call_indices = [index for index, (_, target) in enumerate(move_calls) if target == item[0]]
    require(len(item_call_indices) == 1, "Single-item move must decode exactly one ItemInfo")
    argument_types = ["ItemInfo", "i64", "i32", "i32", "i32"]
    argument_names = ["item", "container", "screen", "cellX", "cellY"]
    argument_targets = [item[0]] + [symbol(symbols, "<" + kind + DECODE)[0]
                                    for kind in argument_types[1:]]
    decode_calls = move_calls[item_call_indices[0]:item_call_indices[0] + 6]
    require([target for _, target in decode_calls] == argument_targets + [symbol(symbols, DESERIALIZER_END)[0]],
            "Move wire must decode ItemInfo, i64 container, i32 screen, i32 cellX, i32 cellY before end")
    move_arguments = [{"name": name, "type": kind, "call": hex(call), "decoder": hex(target)}
                      for name, kind, (call, target) in zip(argument_names, argument_types, decode_calls)]
    batch_calls = direct_calls(elf, symbol(symbols, WIRE_PREFIX + "update_item_database_batch_impl"))
    require(vector[0] in [target for _, target in batch_calls], "Batch wrapper no longer decodes Vec<ItemInfo>")
    vector_calls = direct_calls(elf, vector)
    require(vector_calls and vector_calls[0][1] == symbol(symbols, "<i32" + DECODE)[0],
            "ItemInfo vector no longer starts with an i32 count")
    require(item[0] in [target for _, target in vector_calls], "Vector no longer calls the ItemInfo decoder")
    single_item_database = {}
    decoder_addresses = {address for name, values in symbols.items() if name.endswith(DECODE)
                         for address, _ in values}
    for kind in ("insert", "delete"):
        if kind not in operations:
            continue
        calls = direct_calls(elf, symbol(symbols, operations[kind]["symbol"]))
        item_calls = [(call, target) for call, target in calls if target in decoder_addresses]
        require(len(item_calls) == 1 and item_calls[0][1] == item[0],
                f"{kind} wire must decode exactly one ItemInfo and no other arguments")
        item_call = item_calls[0][0]
        item_index = calls.index(item_calls[0])
        next_calls = calls[item_index + 1:item_index + 2]
        require(next_calls == [(item_call + 8, symbol(symbols, DESERIALIZER_END)[0])],
                f"{kind} wire must call end immediately after ItemInfo decoding")
        single_item_database[kind] = {"type": "ItemInfo", "call": hex(item_call),
                                      "decoder": hex(item[0]), "end_call": hex(item_call + 8)}
    recent_arguments = {}
    end = symbol(symbols, DESERIALIZER_END)[0]
    for kind, types, names in (
            ("freeform", ["alloc::string::String", "alloc::string::String", "i32", "i32", "bool"],
             ["package", "activity", "taskId", "userId", "flag"]),
            ("split", ["i32"], ["taskId"])):
        if kind not in operations:
            continue
        calls = direct_calls(elf, symbol(symbols, operations[kind]["symbol"]))
        decoded = [(call, target) for call, target in calls if target in decoder_addresses or target == end]
        expected = [symbol(symbols, "<" + item_type + DECODE)[0] for item_type in types] + [end]
        require([target for _, target in decoded] == expected,
                f"{kind} wire must decode {', '.join(types)} then end, with no extra arguments")
        first = calls.index(decoded[0])
        require(calls[first:first + len(expected)] == decoded,
                f"{kind} argument decoding must end before other calls")
        recent_arguments[kind] = {
            "arguments": [{"name": name, "type": item_type, "call": hex(call), "decoder": hex(target)}
                          for name, item_type, (call, target) in zip(names, types, decoded)],
            "end_call": hex(decoded[-1][0])}
    grid_getters = {}
    for axis in ("x", "y"):
        name = GRID_GETTER_PREFIX + axis
        address, size = symbol(symbols, name)
        require((address, size) == (baseline["grid_" + axis], 0xac),
                f"Grid {axis} getter does not match selected baseline")
        require(elf.words(address, 3) == GRID_GETTER_PROLOGUE,
                f"Grid {axis} getter prologue differs from baseline")
        require(elf.words(address + 0x40, 9) == (
            baseline["grid_" + axis + "_load"], 0x085f7d09, 0x7100053f,
            0x54000201, 0x0809fd1f, 0x35ffff89, 0xa9417bfd, 0x910083ff, 0xd65f03c0),
            f"Grid {axis} getter no longer returns the configured i32 through w0")
        grid_getters[axis] = {"address": hex(address), "symbol": name,
                              "abi": "i32 ()", "prologue": [f"{word:08x}" for word in GRID_GETTER_PROLOGUE]}
    sound_symbol = ("<engine_platform::plugin::platform::platform_plugin::PlatformHandler as "
                    "engine_platform::channel::platform_channel::PlatformMessageHandler>::play_sound")
    sound_address, sound_size = symbol(symbols, sound_symbol)
    require(sound_size == 20 and elf.words(sound_address, 4) == (
        0x34000041, 0xd65f03c0, 0x2a1f03e0, 0x52800021),
        "System click no longer passes effect 0 and current-user Option 1")
    sound_plt = branch_target(sound_address + 16, elf.words(sound_address + 16, 1)[0])
    require(import_at_plt(elf, elf.plt_imports(), sound_plt) == "audio_manager_play_sound_effect",
            "System click no longer calls the expected public audio API")
    motion = verify_motion_contract(elf, symbols, baseline)
    lifecycle = verify_lifecycle_contract(elf, symbols, baseline)
    evidence = {"profile": profile, "sample": str(sample.resolve()),
            "sha256": hashlib.sha256(data).hexdigest(),
            "debug_sha256": hashlib.sha256(debug).hexdigest(),
            "dispatcher": hex(dispatcher), "table": hex(table[2]), "stub_base": hex(table[3]),
            "operations": operations, "reload": {"address": hex(reload_address), "symbol": RELOAD,
            "prologue": [f"{word:08x}" for word in PROLOGUE]},
            "decoder": {"vector": hex(vector[0]), "item": hex(item[0]), "count_type": "i32",
                        "item_layout": item_layout,
                        "move_arguments": move_arguments, "move_tail_bytes": 20,
                        "move_end_call": hex(decode_calls[-1][0]),
                        "single_item_database": single_item_database,
                        "recent_arguments": recent_arguments},
            "grid_getters": grid_getters,
            "system_click": {"address": hex(sound_address), "effect": 0, "user_option": 1,
                             "import": "audio_manager_play_sound_effect"},
            "motion": motion,
            "lifecycle": lifecycle,
            "scope": "offline ELF contract only; no target execution or runtime compatibility claim"}
    if flutter is not None:
        evidence["semantics"] = verify_semantics_contract(elf, symbols, Elf64(flutter.read_bytes()))
        evidence["semantics"]["sample"] = str(flutter.resolve())
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", type=Path, help="libapp_launcher.so to inspect")
    parser.add_argument("--llvm-nm", required=True, type=Path, help="Existing llvm-nm executable")
    parser.add_argument("--profile", required=True, choices=BASELINES)
    parser.add_argument("--batch-op", type=int, help="Override expected batch opcode (also useful as a negative check)")
    parser.add_argument("--move-op", type=int, help="Override expected single-item move opcode")
    parser.add_argument("--flutter", type=Path, help="Optional 7748 libhyper_os_flutter.so semantics contract")
    parser.add_argument("--json", action="store_true", help="Print the evidence as JSON")
    args = parser.parse_args()
    try:
        evidence = verify(args.sample, args.llvm_nm, args.profile, args.batch_op, args.move_op, args.flutter)
    except (ContractError, OSError, UnicodeError, lzma.LZMAError, subprocess.TimeoutExpired) as error:
        print("FAIL: " + str(error), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(evidence, ensure_ascii=False, indent=2))
    else:
        print(f"PASS: {args.profile} offline launcher contract ({evidence['sha256']})")
        for kind, operation in evidence["operations"].items():
            print(f"  {kind}: op {operation['opcode']} -> {operation['target']} {operation['symbol']}")
        print(f"  reload: {evidence['reload']['address']}; prologue verified")
        print(f"  decoder: Vec<ItemInfo> {evidence['decoder']['vector']} -> ItemInfo {evidence['decoder']['item']}")
        print("  move wire: ItemInfo + i64 container + i32 screen + i32 cellX + i32 cellY (20-byte tail)")
        if evidence["decoder"]["single_item_database"]:
            print("  insert/delete wire: exactly one ItemInfo, then end; no vector count or tail")
        if evidence["decoder"]["recent_arguments"]:
            print("  recents wire: freeform String package/activity + i32 task/user + bool; split i32 task; exact end verified")
        print(f"  grid getters: x {evidence['grid_getters']['x']['address']}, y {evidence['grid_getters']['y']['address']}; i32 () verified")
        print(f"  system click: {evidence['system_click']['address']}; effect 0 / current-user Option 1 to public audio API verified")
        print(f"  motion: {evidence['motion']['address']}; void (scene*, event*) with event x1; LauncherUi callers and clone/setAction/drop imports verified")
        print(f"  focus: {evidence['lifecycle']['focus']['address']}; void (window*, bool) with focus w1 verified")
        key = evidence['lifecycle']['key']
        print(f"  key: {key['address']}; {key['abi']} with event {key['event_register']} and key getter imports verified")
        print(f"  back gesture: {evidence['lifecycle']['back']['address']}; void (helper*) with committed gesture caller and callback cleanup verified")
        print(f"  edge redirect: {evidence['lifecycle']['redirect']['address']}; native void (bool) setter verified")
        if "semantics" in evidence:
            print("  7748 semantics: exported interface, holder ownership, bool dispatch and weak task lifetime verified")
        print("  Offline evidence only; the launcher was not executed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
