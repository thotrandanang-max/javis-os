"""Regression coverage for live MCP attachment sending and retained staging files."""
import ast
import asyncio
import importlib.util
from pathlib import Path
import shutil
import sys
import tempfile
import types
import unittest
from unittest.mock import AsyncMock, patch
import uuid

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('zalo_cli_under_test', ROOT / 'server/zalo_cli.py')
core = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'winproc': types.SimpleNamespace(no_window=lambda: 0)}):
    spec.loader.exec_module(core)
tree = ast.parse((ROOT / 'server/channels/zalo_personal.py').read_text(encoding='utf-8'))
function = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == 'gui_anh')
namespace = {'localefmt': types.SimpleNamespace(chu=lambda vi, en: en)}
exec(compile(ast.Module(body=[function], type_ignores=[]), 'bot_attachment_sender', 'exec'), namespace)
send_bot_images = namespace['gui_anh']

class RepairTests(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='zalo-mcp-retained-'))
        self.root.mkdir(parents=True, exist_ok=True)
        self.home = self.root / 'account-home'
        self.vault = self.root / 'vault'
        self.vault.mkdir()
        self.source = self.vault / 'image.png'
        self.source.write_bytes(b'original image test payload')
        self.original_bytes = self.source.read_bytes()
        self.connection = {'id': 'selected-account', 'env': {'HOME': str(self.home)}}
        self.go = AsyncMock(return_value={'success': True, 'sent': 1, 'messageIds': ['verified-id']})
        self.channel = types.SimpleNamespace(ket_noi_theo_id=lambda connection_id: self.connection if connection_id == 'selected-account' else None, _goi=self.go)
        self.context = types.SimpleNamespace(vault_root=self.vault)
        self.connections = [{'id': 'selected-account', 'label': 'Selected', 'home': str(self.home)}]

    async def send(self, files=None, **kwargs):
        with patch.dict(sys.modules, {'zalo_personal_channel': self.channel}):
            return await core.send_files('selected-account', str(self.home), 'owner-thread', files or [self.source], **kwargs)

    def retained_copies(self):
        box = core.outbox_dir(str(self.home))
        return [path for path in box.rglob('*') if path.is_file()] if box.exists() else []

    def assert_original_retained(self):
        self.assertEqual(self.source.read_bytes(), self.original_bytes)

    async def test_images_use_selected_live_mcp_and_keep_copies(self):
        with patch.object(core, 'run_cli', side_effect=AssertionError('CLI must never run')):
            ok, data, error = await self.send(caption='Keep literal & | $() content', thread_type=1)
        self.assertTrue(ok, error)
        self.assertEqual(data['messageIds'], ['verified-id'])
        conn, tool, args = self.go.call_args.args
        self.assertIs(conn, self.connection)
        self.assertEqual(tool, 'zalo_send_file')
        self.assertEqual(args['threadType'], 1)
        self.assertEqual(args['caption'], 'Keep literal & | $() content')
        self.assertTrue(Path(args['paths'][0]).is_relative_to(core.outbox_dir(str(self.home))))
        self.assertEqual(Path(args['paths'][0]).read_bytes(), self.original_bytes)
        self.assert_original_retained()

    async def test_regular_file_uses_same_mcp_path(self):
        document = self.vault / 'report.pdf'
        document.write_bytes(b'report payload')
        ok, _, _ = await self.send([document])
        self.assertTrue(ok)
        self.assertEqual(self.go.call_args.args[2]['threadType'], 0)
        self.assertEqual(self.retained_copies()[0].read_bytes(), b'report payload')

    async def test_rejection_keeps_copies_and_is_not_success(self):
        self.go.return_value = {'success': False, 'error': 'not connected'}
        ok, _, error = await self.send()
        self.assertFalse(ok)
        self.assertIn('not connected', error)
        self.assertEqual(len(self.retained_copies()), 1)
        self.assert_original_retained()

    async def test_timeout_keeps_copies_and_never_retries(self):
        self.go.side_effect = TimeoutError('uncertain delivery')
        ok, _, error = await self.send()
        self.assertFalse(ok)
        self.assertTrue(core.is_timeout(error))
        self.assertIn('before retrying', error)
        self.go.assert_awaited_once()
        self.assertEqual(len(self.retained_copies()), 1)

    async def test_cancelled_send_keeps_copies(self):
        self.go.side_effect = asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await self.send()
        self.assertEqual(len(self.retained_copies()), 1)
        self.assert_original_retained()

    async def test_old_mcp_does_not_fall_back_or_delete(self):
        self.go.side_effect = RuntimeError('Tool zalo_send_file not found')
        ok, _, error = await self.send()
        self.assertFalse(ok)
        self.assertIn('update and reconnect', error)
        self.assertEqual(len(self.retained_copies()), 1)
        self.go.assert_awaited_once()

    async def test_missing_connection_never_sends(self):
        self.channel.ket_noi_theo_id = lambda cid: None
        ok, _, _ = await self.send()
        self.assertFalse(ok)
        self.go.assert_not_awaited()
        self.assertEqual(self.retained_copies(), [])

    async def test_wrong_account_home_is_rejected(self):
        self.connection['env']['HOME'] = str(self.root / 'different-account')
        ok, _, error = await self.send()
        self.assertFalse(ok)
        self.assertIn('does not match', error)
        self.go.assert_not_awaited()
        self.assertEqual(self.retained_copies(), [])

    async def test_duplicate_names_do_not_overwrite(self):
        folders = [self.vault / str(i) for i in range(3)]
        files = []
        for i, name in enumerate(['A.txt', 'a.txt', 'a (2).txt']):
            folders[i].mkdir()
            path = folders[i] / name
            path.write_bytes(bytes([i]))
            files.append(path)
        self.go.return_value = {'success': True, 'sent': 3}
        ok, _, _ = await self.send(files)
        self.assertTrue(ok)
        copied = self.retained_copies()
        self.assertEqual(len(copied), 3)
        self.assertEqual(len({p.name.casefold() for p in copied}), 3)
        self.assertEqual({p.read_bytes() for p in copied}, {b'\x00', b'\x01', b'\x02'})
        self.assertTrue(all((p.exists() for p in files)))

    async def test_copy_failure_retains_previous_copies(self):
        missing = self.vault / 'missing.png'
        ok, _, error = await self.send([self.source, missing])
        self.assertFalse(ok)
        self.assertIn('retained', error)
        self.go.assert_not_awaited()
        self.assertGreaterEqual(len(self.retained_copies()), 1)
        self.assert_original_retained()

    async def test_malformed_response_not_treated_as_confirmation(self):
        self.go.return_value = {'success': 'false'}
        ok, _, _ = await self.send()
        self.assertFalse(ok)
        self.assertEqual(len(self.retained_copies()), 1)

    async def test_invalid_thread_type_does_not_send(self):
        ok, _, _ = await self.send(thread_type=7)
        self.assertFalse(ok)
        self.go.assert_not_awaited()

    async def test_bot_uses_selected_mcp_for_group(self):
        with patch.dict(sys.modules, {'zalo_cli': core, 'zalo_personal_channel': self.channel}), patch.object(core, 'run_cli', side_effect=AssertionError('No CLI')):
            ok, error = await send_bot_images({'id': 'selected-account'}, 'owner-thread', [self.source], 'group')
        self.assertTrue(ok, error)
        self.assertEqual(self.go.call_args.args[2]['threadType'], 1)
        self.assertEqual(len(self.retained_copies()), 1)

    async def test_bot_failure_keeps_staging_and_propagates(self):
        self.go.return_value = {'success': False, 'error': 'rejected'}
        with patch.dict(sys.modules, {'zalo_cli': core, 'zalo_personal_channel': self.channel}):
            ok, error = await send_bot_images({'external_id': 'selected-account'}, 'owner-thread', [self.source])
        self.assertFalse(ok)
        self.assertIn('rejected', error)
        self.assertEqual(len(self.retained_copies()), 1)

    async def test_fifty_images_are_sent_as_five_mcp_batches(self):

        async def confirm(conn, tool, args):
            return {'success': True, 'sent': len(args['paths']), 'messageIds': [str(len(args['paths']))]}
        self.go.side_effect = confirm
        ok, data, error = await self.send([self.source] * 50, caption='first batch only')
        self.assertTrue(ok, error)
        self.assertEqual(data['sent'], 50)
        self.assertEqual(self.go.await_count, 5)
        self.assertTrue(all((len(call.args[2]['paths']) == 10 for call in self.go.await_args_list)))
        self.assertEqual([call.args[2]['caption'] for call in self.go.await_args_list], ['first batch only', '', '', '', ''])
        self.assertEqual(len(self.retained_copies()), 50)
        self.assert_original_retained()

    async def test_partial_delivery_stops_without_replaying_confirmed_batch(self):
        self.go.side_effect = [{'success': True, 'sent': 10, 'messageIds': ['first']}, RuntimeError('second batch rejected')]
        ok, data, error = await self.send([self.source] * 25)
        self.assertFalse(ok)
        self.assertEqual(data['sent'], 10)
        self.assertEqual(data['messageIds'], ['first'])
        self.assertIn('partial delivery', error)
        self.assertEqual(self.go.await_count, 2)
        self.assertEqual(len(self.retained_copies()), 25)

    async def test_more_than_fifty_images_are_rejected_before_staging(self):
        ok, _, _ = await self.send([self.source] * 51)
        self.assertFalse(ok)
        self.go.assert_not_awaited()
        self.assertEqual(self.retained_copies(), [])

    async def test_more_than_ten_regular_files_are_rejected(self):
        document = self.vault / 'report.pdf'
        document.write_bytes(b'pdf')
        ok, _, _ = await self.send([document] * 11)
        self.assertFalse(ok)
        self.go.assert_not_awaited()

    async def test_count_mismatch_is_not_confirmed_and_not_retried(self):
        self.go.return_value = {'success': True, 'sent': 1}
        ok, _, error = await self.send([self.source] * 2)
        self.assertFalse(ok)
        self.assertIn('uncertain delivery', error)
        self.go.assert_awaited_once()
        self.assertEqual(len(self.retained_copies()), 2)

if __name__ == '__main__':
    unittest.main(verbosity=2)
