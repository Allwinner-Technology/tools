#!/usr/bin/env python3

"""
gbl_toc1_cert_helper.py - GBL PE Certificate Table manipulation for TOC1 signing

This tool prepares the Google-signed GBL EFI binary for Allwinner TOC1
signing by pre-allocating space for the PE Certificate Table, and after
TOC1 signing, inserts the AW certificate into the reserved space.

GBL Image Layout:

  BEFORE prepare:                    AFTER prepare (cert_dir updated):
  +---------------------+            +---------------------+
  | PE Header           |            | PE Header           |
  |  (DOS + NT + Opt)   |            |  (DOS + NT + Opt    |
  |                     |            |   + cert_dir)       |
  | ...                 |            | ...                 |
  | .text, .data, ...   |            | .text, .data, ...   |
  | ...                 |            | ...                 |
  +---------------------+            +---------------------+
  | Google AVB footer   |            | Google AVB footer   |
  +---------------------+            +---------------------+
  (NO cert table yet)                (cert_dir updated, no cert data)
				     TOC1 hashes this file only

  AFTER insert (final signed image):
  +---------------------+
  | PE Header           |
  |  (DOS + NT + Opt    |
  |   + cert_dir)       |
  | ...                 |
  | .text, .data, ...   |
  | ...                 |
  +---------------------+
  | Google AVB footer   |
  +---------------------+
  | Cert Table (AW cert)| <-- appended gbl.crtpt, padded to cert_dir Size
  +---------------------+
  | Google AVB footer   | <-- copy of the footer above, at absolute EOF,
  +---------------------+     for gblsigntool `info`

  PE Header Detail (cert directory entry):
  +---------------------------+
  | DOS Header (MZ)           |
  |   e_lfanew ---------------+---> offset to PE signature
  +---------------------------+
  | PE Signature (PE\0\0)     |
  | File Header               |
  | Optional Header           |
  |   ...                     |
  |   DataDirectory[4] -------+---> { RVA=cert_offset, Size=4096 }
  |   (Security entry)        |     (excluded from Authenticode digest)
  +---------------------------+

  Hash Coverage:
  TOC1 hash = SHA-256(file content up to cert_offset)
  The cert data appended after signing is NOT included in the hash.
  At verification, only hash up to cert_offset to reproduce the same hash.

Build flow:
  1. Google signs GBL with gblsigntool.py -> gbl_google_signed.efi
  2. gbl_toc1_cert_helper.py prepare gbl_google_signed.efi gbl_prepared.efi
  3. Copy gbl_prepared.efi -> gbl.fex (used by dragon_toc.cfg)
  4. Run pack (dragon_securetool) -> produces gbl.crtpt in TOC1
	 TOC1 hashes the prepared file (cert not yet appended)
  5. gbl_toc1_cert_helper.py insert gbl_prepared.efi gbl.crtpt gbl_final.efi
	 appends cert + padding + a copy of the Google AVB footer at EOF
	 (the terminal footer makes gblsigntool `info` succeed)
  6. Write gbl_final.efi to ESP partition as EFI/BOOT/BOOTAA64.EFI

Hash consistency mechanism:
  - TOC1 signs the prepared file (cert_dir updated, cert not yet appended)
  - TOC1 hash = SHA-256([PE binary] [AVB footer])
  - After TOC1 signing, insert appends the actual cert at cert_offset and
	a terminal AVB footer at the absolute EOF - neither is in the TOC1 hash
  - At verification, U-Boot hashes only up to cert_offset to
	reproduce the same hash that TOC1 computed
  - gblsigntool verify truncates at cert_offset (erases the cert table)
	before checking, leaving the original Google footer at the tail;
	gblsigntool info reads the terminal footer at the absolute EOF
  - The cert_table_offset and cert_table_size in the PE header are
	within the hashed region, so they are integrity-protected

Google VTS compliance:
  - Google's AVB footer is preserved (inside the signed region)
  - PE cert table directory entry (8 bytes) is excluded from
	Authenticode digest, so modifying it does not break Google's sig
  - VTS can still verify Google's signature in the inner AVB footer
"""

import struct
import sys
import os

# --- PE/COFF constants ---
IMAGE_DOS_SIGNATURE = 0x5A4D       # MZ
PE_SIGNATURE = 0x00004550          # PE\0\0
IMAGE_NT_OPTIONAL_HDR32_MAGIC = 0x10b
IMAGE_NT_OPTIONAL_HDR64_MAGIC = 0x20b
IMAGE_DIRECTORY_ENTRY_SECURITY = 4

# --- AW certificate constants ---
AW_CERT_MAGIC = b'AW_SIGN!'
AW_CERT_MAX_SIZE = 4096
# Align cert table data to 8 bytes per PE spec
CERT_TABLE_ALIGNMENT = 8

# --- AVB footer constants ---
AVB_FOOTER_MAGIC = b'AVBf'
AVB_FOOTER_SIZE = 64

# --- Version ---
VERSION = "1.1.0"


def parse_pe_header(data):
	"""
	Parse PE headers to locate the Certificate Table directory entry.

	Returns dict with:
		cert_dir_entry_off: file offset of the 8-byte directory entry (RVA+Size)
		cert_rva:           current Certificate Table RVA (0 if none)
		cert_size:          current Certificate Table Size (0 if none)
		opt_hdr_off:        file offset of optional header
		is_pe_plus:         True if PE32+ (64-bit)
		e_lfanew:           PE header offset
	"""
	if len(data) < 64:
		raise ValueError("File too small for DOS header")

	e_magic, = struct.unpack_from('<H', data, 0)
	if e_magic != IMAGE_DOS_SIGNATURE:
		raise ValueError("Not a PE file (bad MZ magic: 0x%04x)" % e_magic)

	e_lfanew, = struct.unpack_from('<I', data, 0x3C)[0:1]

	if len(data) < e_lfanew + 24:
		raise ValueError("File too small for PE headers")

	pe_sig, = struct.unpack_from('<I', data, e_lfanew)
	if pe_sig != PE_SIGNATURE:
		raise ValueError("Bad PE signature: 0x%08x" % pe_sig)

	opt_hdr_off = e_lfanew + 24
	opt_magic, = struct.unpack_from('<H', data, opt_hdr_off)

	if opt_magic == IMAGE_NT_OPTIONAL_HDR64_MAGIC:
		is_pe_plus = True
		# PE32+: data dirs start at opt_hdr + 112, each entry is 8 bytes (RVA + Size)
		# Ref: Microsoft PE Format spec - Optional Header Data Directories
		cert_dir_off = opt_hdr_off + 112 + 8 * IMAGE_DIRECTORY_ENTRY_SECURITY
	elif opt_magic == IMAGE_NT_OPTIONAL_HDR32_MAGIC:
		is_pe_plus = False
		# PE32: data dirs start at opt_hdr + 96, each entry is 8 bytes (RVA + Size)
		cert_dir_off = opt_hdr_off + 96 + 8 * IMAGE_DIRECTORY_ENTRY_SECURITY
	else:
		raise ValueError("Unknown optional header magic: 0x%04x" % opt_magic)

	cert_rva, cert_size = struct.unpack_from('<II', data, cert_dir_off)

	return {
		'cert_dir_entry_off': cert_dir_off,
		'cert_rva': cert_rva,
		'cert_size': cert_size,
		'opt_hdr_off': opt_hdr_off,
		'is_pe_plus': is_pe_plus,
		'e_lfanew': e_lfanew,
	}


def update_cert_dir_entry(data, entry_off, rva, size):
	"""Update the 8-byte Certificate Table directory entry in the PE header."""
	buf = bytearray(data)
	struct.pack_into('<II', buf, entry_off, rva, size)
	return bytes(buf)


def find_avb_footer(data, limit=None):
	"""
	Return the last well-formed 64-byte AVB footer found in data[:limit].

	A valid footer starts with magic 'AVBf' and has version major == 1.
	The Google-signed GBL ends with exactly one such footer, so this returns
	it. The returned copy is re-appended at the absolute EOF of the final
	image by cmd_insert() so gblsigntool `info` can find a footer there.
	"""
	if limit is None:
		limit = len(data)
	search = 0
	best = None
	while True:
		pos = data.find(AVB_FOOTER_MAGIC, search)
		if pos < 0 or pos + AVB_FOOTER_SIZE > limit:
			break
		major, = struct.unpack_from('>I', data, pos + 4)
		if major == 1:
			best = data[pos:pos + AVB_FOOTER_SIZE]
		search = pos + 1
	return best


def cmd_prepare(args):
	"""
	Update PE Certificate Table directory entry to point to end of file.

	This MUST be done before TOC1 signing so that:
	- cert_table_offset and cert_table_size are in the signed region
	- TOC1 hash covers these values in PE header

	Note: We do NOT append zeroed space here. The cert will be appended
	after TOC1 signing. The TOC1 hash only covers the original file content.

	The original Google-signed GBL may already have a Security directory
	entry pointing to Google's Authenticode certificate. We overwrite
	this 8-byte directory entry to point to our new AW cert space.
	This is safe because the PE Authenticode digest EXCLUDES the data
	directory entry itself (per PE/COFF spec), so modifying it does NOT
	break Google's Authenticode signature.

	After TOC1 signing, use cmd_insert() to append the actual cert.
	"""
	input_path = args[0]
	output_path = args[1]

	with open(input_path, 'rb') as f:
		data = f.read()

	pe = parse_pe_header(data)
	file_size = len(data)

	if pe['cert_rva'] != 0 and pe['cert_size'] != 0:
		# Note: input has existing Security dir entry, will overwrite with AW cert space
		pass

	# Cert will be appended at end of file (after TOC1 signing)
	# Calculate the offset where cert will be placed
	alloc_size = AW_CERT_MAX_SIZE
	cert_off = file_size

	# Ensure alignment
	padding = 0
	if cert_off % CERT_TABLE_ALIGNMENT != 0:
		padding = CERT_TABLE_ALIGNMENT - (cert_off % CERT_TABLE_ALIGNMENT)
		cert_off = file_size + padding

	# Update PE header: set cert directory entry (RVA=file_offset, Size)
	data = update_cert_dir_entry(data, pe['cert_dir_entry_off'],
								 cert_off, alloc_size)

	# Output: original data only (no appended cert space)
	# The cert will be appended by cmd_insert() after TOC1 signing
	with open(output_path, 'wb') as f:
		f.write(data)

	return 0


def cmd_insert(args):
	"""
	Append the AW certificate (gbl.crtpt) to the prepared GBL file.

	This is done AFTER TOC1 signing. The cert data is appended at the
	offset declared in the PE header's cert directory entry, followed by
	a copy of the Google AVB footer at the absolute EOF (see module doc).

	Final image layout:
	  [0, cert_off)               hashed/signed by TOC1 + read by U-Boot
	  [cert_off, cert_off+Size)   AW certificate (gbl.crtpt), zero padded
	  [cert_off+Size, +64)        copy of the Google 64-byte AVB footer
	                              (NOT covered by TOC1 hash)

	The terminal AVB footer makes gblsigntool `info` succeed (it checks
	for a footer at the absolute EOF first). gblsigntool `verify` erases
	the cert table (truncates at cert_off) before checking, leaving the
	original Google footer at the tail, so it still passes too.

	The TOC1 hash only covers the original file (before cert append).
	At verification, U-Boot hashes only up to cert_table_offset,
	reproducing the same hash that TOC1 computed.
	"""
	prepared_path = args[0]
	cert_path = args[1]
	output_path = args[2]

	with open(prepared_path, 'rb') as f:
		data = bytearray(f.read())

	with open(cert_path, 'rb') as f:
		cert_data = f.read()

	pe = parse_pe_header(bytes(data))
	cert_off = pe['cert_rva']
	cert_sz = pe['cert_size']

	if cert_off == 0 or cert_sz == 0:
		print("  ERROR: no cert table space declared in PE header")
		return 1

	if len(cert_data) > cert_sz:
		print("  ERROR: cert (%d bytes) exceeds allocated space (%d bytes)" % (
			len(cert_data), cert_sz))
		return 1

	# Verify AW cert magic
	if cert_data[:len(AW_CERT_MAGIC)] != AW_CERT_MAGIC:
		print("  ERROR: cert file does not have AW_SIGN! magic")
		return 1

	# The prepared file does not have cert space yet
	# cert_off should be at or after the current file end
	file_size = len(data)

	if cert_off < file_size:
		print("  ERROR: cert offset (%d) is within file (%d bytes)" % (
			cert_off, file_size))
		return 1

	# Keep the Google AVB footer of the hashed region and re-append it at
	# the absolute EOF of the final image (see module doc).
	# Look it up over the original prepared bytes only, so that bytes of the
	# cert we append below cannot be mistaken for the footer.
	avb_footer = find_avb_footer(data, file_size)
	if avb_footer is None:
		print("  ERROR: no valid AVB footer found in prepared GBL")
		return 1
	if file_size < AVB_FOOTER_SIZE or avb_footer != bytes(data[-AVB_FOOTER_SIZE:]):
		print("  WARNING: Google AVB footer is not at the very end of the "
			  "prepared file; copying the last valid footer found")

	# Append padding if needed (for alignment)
	if cert_off > file_size:
		padding = cert_off - file_size
		data.extend(b'\x00' * padding)

	# Append the cert data, padded to allocated size
	# NOTE: cert_dir Size was set in prepare (before TOC1 signing), so we
	# must pad to that size. We cannot modify cert_dir after TOC1 signing
	# because the PE header is within the TOC1 hashed region.
	data.extend(cert_data)
	if len(cert_data) < cert_sz:
		data.extend(b'\x00' * (cert_sz - len(cert_data)))

	# Terminal 64-byte AVB footer at the absolute EOF, pointing at the same
	# vbmeta. gblsigntool `info` requires a footer here.
	data.extend(avb_footer)

	with open(output_path, 'wb') as f:
		f.write(data)

	return 0


def cmd_info(args):
	"""Print PE header and cert table info for a GBL file."""
	path = args[0]

	with open(path, 'rb') as f:
		data = f.read()

	pe = parse_pe_header(data)

	print("  File: %s (%d bytes)" % (path, len(data)))
	print("  PE type: %s" % ("PE32+" if pe['is_pe_plus'] else "PE32"))
	print("  e_lfanew: 0x%x" % pe['e_lfanew'])
	print("  Optional header offset: 0x%x" % pe['opt_hdr_off'])
	print("  Cert dir entry offset:  0x%x" % pe['cert_dir_entry_off'])
	print("  Cert table RVA:   0x%x (%d)" % (pe['cert_rva'], pe['cert_rva']))
	print("  Cert table Size:  %d" % pe['cert_size'])

	if pe['cert_rva'] != 0 and pe['cert_size'] != 0:
		cert_off = pe['cert_rva']
		if cert_off + 8 <= len(data):
			magic = data[cert_off:cert_off + len(AW_CERT_MAGIC)]
			if magic == AW_CERT_MAGIC:
				print("  Cert table: contains AW certificate")
			elif data[cert_off:cert_off + 4] == b'\x00\x00\x00\x00':
				print("  Cert table: reserved (zeroed, awaiting cert insertion)")
			else:
				print("  Cert table: contains data (first 8 bytes: %s)" %
					  magic.hex())
	else:
		print("  Cert table: not present")

	return 0


def main():
	if len(sys.argv) < 2:
		print("Usage: %s <command> [args...]" % sys.argv[0])
		print("")
		print("Commands:")
		print("  prepare <input_gbl> <output_prepared>")
		print("      Pre-allocate PE cert table space before TOC1 signing")
		print("")
		print("  insert <prepared_gbl> <cert.crtpt> <output_final>")
		print("      Insert AW cert into prepared GBL after TOC1 signing")
		print("")
		print("  info <gbl_file>")
		print("      Print PE header and cert table info")
		print("")
		print("  --version")
		print("      Show version information")
		return 1

	cmd = sys.argv[1]

	if cmd == '--version':
		print("gbl_pe_cert.py version %s" % VERSION)
		return 0

	args = sys.argv[2:]

	commands = {
		'prepare': (cmd_prepare, 2,
					'<input_gbl> <output_prepared>'),
		'insert':  (cmd_insert,  3,
					'<prepared_gbl> <cert.crtpt> <output_final>'),
		'info':    (cmd_info,    1,
					'<gbl_file>'),
	}

	if cmd not in commands:
		print("Unknown command: %s" % cmd)
		return 1

	func, nargs, usage = commands[cmd]
	if len(args) < nargs:
		print("Usage: %s %s %s" % (sys.argv[0], cmd, usage))
		return 1

	return func(args)


if __name__ == '__main__':
	sys.exit(main())
