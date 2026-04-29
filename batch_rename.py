#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量文件重命名工具
支持占位符：
  {n}   - 序号
  {ext} - 原扩展名
  {date} - 文件修改日期 (格式: YYYY-MM-DD)
"""

import argparse
import errno
import os
import re
import sys
from datetime import datetime
from enum import Enum
from pathlib import Path


class ErrorType(Enum):
    INVALID_FOLDER = "无效的文件夹路径"
    FOLDER_NOT_FOUND = "文件夹不存在"
    NOT_A_DIRECTORY = "路径不是文件夹"
    MISSING_SEQUENCE_PLACEHOLDER = "缺少必要的 {n} 占位符"
    EMPTY_FOLDER = "文件夹为空"
    ILLEGAL_CHARACTER = "文件名包含非法字符"
    PERMISSION_ERROR = "权限不足"
    FILE_EXISTS = "目标文件已存在"
    RENAME_FAILED = "重命名失败"
    INVALID_TEMPLATE = "模板格式错误"


class RenameError(Exception):
    def __init__(self, error_type: ErrorType, message: str = ""):
        self.error_type = error_type
        self.message = message
        super().__init__(f"{error_type.value}: {message}" if message else error_type.value)


class ConflictStrategy(Enum):
    SKIP = "skip"
    OVERWRITE = "overwrite"
    AUTO_RENAME = "auto-rename"


def get_file_modification_date(file_path: Path) -> str:
    """获取文件修改日期，格式为 YYYY-MM-DD"""
    try:
        timestamp = file_path.stat().st_mtime
        return datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d')
    except Exception as e:
        raise RenameError(ErrorType.RENAME_FAILED, f"无法获取文件修改日期: {e}")


def contains_illegal_chars(filename: str) -> tuple[bool, list[str]]:
    """检查文件名是否包含非法字符，返回 (是否包含, 非法字符列表)"""
    illegal_chars = set()
    
    if sys.platform == 'win32':
        windows_illegal = r'<>:"/\|?*'
        for char in windows_illegal:
            if char in filename:
                illegal_chars.add(char)
    else:
        if '/' in filename:
            illegal_chars.add('/')
    
    control_chars = [chr(i) for i in range(32)]
    for char in control_chars:
        if char in filename:
            illegal_chars.add(char)
    
    return len(illegal_chars) > 0, sorted(list(illegal_chars))


def filter_illegal_chars(filename: str, replacement: str = '_') -> str:
    """过滤文件名中的非法字符"""
    if sys.platform == 'win32':
        filename = re.sub(r'[<>:"/\\|?*]', replacement, filename)
    else:
        filename = filename.replace('/', replacement)
    
    filename = ''.join([c for c in filename if ord(c) >= 32])
    
    return filename


def get_target_files(folder_path: Path, include_hidden: bool = False) -> list[Path]:
    """获取目标文件夹中的所有文件（排除文件夹），按名称排序"""
    files = []
    for item in folder_path.iterdir():
        if item.is_file():
            if not include_hidden and item.name.startswith('.'):
                continue
            files.append(item)
    
    files.sort(key=lambda f: f.name.lower())
    return files


def parse_template(template: str, sequence: int, original_ext: str, mod_date: str, pad_digits: int) -> str:
    """解析命名模板，替换占位符"""
    result = template
    
    has_ext_placeholder = '{ext}' in result
    ext_without_dot = original_ext.lstrip('.')
    
    result = result.replace('{n}', str(sequence).zfill(pad_digits))
    
    if has_ext_placeholder and not ext_without_dot:
        result = result.replace('.{ext}', '')
        result = result.replace('{ext}', '')
    else:
        result = result.replace('{ext}', ext_without_dot)
    
    if '{date}' in result:
        result = result.replace('{date}', mod_date)
    
    if not has_ext_placeholder and original_ext:
        result = result + original_ext
    
    result = result.rstrip('.')
    
    return result


def generate_auto_rename(base_name: str, counter: int) -> str:
    """生成自动重命名的文件名（如 file_1.jpg, file_2.jpg）"""
    path = Path(base_name)
    stem = path.stem
    suffix = path.suffix
    return f"{stem}_{counter}{suffix}"


def generate_preview(
    files: list[Path], 
    template: str, 
    start_num: int, 
    pad_digits: int,
    conflict_strategy: ConflictStrategy
) -> list[tuple[Path, str, str]]:
    """生成重命名预览清单
    
    返回: [(原文件路径, 预览新文件名, 冲突处理说明), ...]
    """
    preview_list = []
    used_names = set()
    
    for idx, file_path in enumerate(files):
        sequence = start_num + idx
        original_ext = file_path.suffix
        
        try:
            mod_date = get_file_modification_date(file_path)
        except RenameError:
            mod_date = datetime.now().strftime('%Y-%m-%d')
        
        new_name = parse_template(template, sequence, original_ext, mod_date, pad_digits)
        
        has_illegal, illegal_chars = contains_illegal_chars(new_name)
        if has_illegal:
            new_name = filter_illegal_chars(new_name)
        
        conflict_note = ""
        target_path = file_path.parent / new_name
        
        if target_path.exists() and target_path != file_path:
            if conflict_strategy == ConflictStrategy.SKIP:
                conflict_note = "[冲突: 将跳过]"
            elif conflict_strategy == ConflictStrategy.OVERWRITE:
                conflict_note = "[冲突: 将覆盖]"
            elif conflict_strategy == ConflictStrategy.AUTO_RENAME:
                counter = 1
                temp_name = new_name
                while (file_path.parent / temp_name).exists() and (file_path.parent / temp_name) != file_path:
                    temp_name = generate_auto_rename(new_name, counter)
                    counter += 1
                conflict_note = f"[冲突: 将重命名为 {temp_name}]"
                new_name = temp_name
        elif new_name in used_names:
            if conflict_strategy == ConflictStrategy.AUTO_RENAME:
                counter = 1
                temp_name = new_name
                while temp_name in used_names:
                    temp_name = generate_auto_rename(new_name, counter)
                    counter += 1
                conflict_note = f"[内部冲突: 将重命名为 {temp_name}]"
                new_name = temp_name
        
        used_names.add(new_name)
        preview_list.append((file_path, new_name, conflict_note))
    
    return preview_list


def print_preview(preview_list: list[tuple[Path, str, str]]):
    """打印预览清单（显示完整路径）"""
    print("\n" + "=" * 100)
    print("重命名预览清单")
    print("=" * 100)
    
    for idx, (old_path, new_name, conflict_note) in enumerate(preview_list, 1):
        new_path = old_path.parent / new_name
        print(f"\n{idx}. 原文件: {old_path}")
        print(f"    新文件: {new_path}")
        if conflict_note:
            print(f"    说明: {conflict_note}")
    
    print("\n" + "=" * 100)
    print(f"共 {len(preview_list)} 个文件将被处理")
    print("=" * 100)


def confirm_execution() -> bool:
    """等待用户确认是否执行"""
    while True:
        response = input("\n是否执行重命名操作？(y/n): ").strip().lower()
        if response in ['y', 'yes']:
            return True
        elif response in ['n', 'no']:
            return False
        else:
            print("请输入 y 或 n")


def execute_rename(
    preview_list: list[tuple[Path, str, str]],
    conflict_strategy: ConflictStrategy
) -> tuple[int, list[tuple[Path, str, ErrorType, str]]]:
    """执行重命名操作，返回成功数量和失败列表
    
    失败列表格式: [(原文件路径, 新文件名, 错误类型, 错误信息), ...]
    """
    success_count = 0
    failed = []
    used_names = set()
    
    for old_path, new_name, _ in preview_list:
        target_path = old_path.parent / new_name
        
        if old_path == target_path:
            success_count += 1
            continue
        
        if target_path.exists():
            if conflict_strategy == ConflictStrategy.SKIP:
                failed.append((old_path, new_name, ErrorType.FILE_EXISTS, "目标文件已存在"))
                continue
            elif conflict_strategy == ConflictStrategy.OVERWRITE:
                try:
                    target_path.unlink()
                except PermissionError:
                    failed.append((old_path, new_name, ErrorType.PERMISSION_ERROR, "无法覆盖目标文件：权限不足"))
                    continue
                except Exception as e:
                    failed.append((old_path, new_name, ErrorType.RENAME_FAILED, f"无法覆盖目标文件：{e}"))
                    continue
            elif conflict_strategy == ConflictStrategy.AUTO_RENAME:
                counter = 1
                temp_name = new_name
                while (old_path.parent / temp_name).exists():
                    temp_name = generate_auto_rename(new_name, counter)
                    counter += 1
                target_path = old_path.parent / temp_name
        
        if target_path.name in used_names and conflict_strategy == ConflictStrategy.AUTO_RENAME:
            counter = 1
            temp_name = target_path.name
            while temp_name in used_names:
                temp_name = generate_auto_rename(target_path.name, counter)
                counter += 1
            target_path = old_path.parent / temp_name
        
        try:
            old_path.rename(target_path)
            used_names.add(target_path.name)
            success_count += 1
        except PermissionError as e:
            failed.append((old_path, str(target_path.name), ErrorType.PERMISSION_ERROR, str(e)))
        except FileNotFoundError as e:
            failed.append((old_path, str(target_path.name), ErrorType.INVALID_FOLDER, str(e)))
        except OSError as e:
            error_type = ErrorType.RENAME_FAILED
            if e.errno == errno.EACCES:
                error_type = ErrorType.PERMISSION_ERROR
            elif e.errno == errno.EEXIST:
                error_type = ErrorType.FILE_EXISTS
            failed.append((old_path, str(target_path.name), error_type, str(e)))
        except Exception as e:
            failed.append((old_path, str(target_path.name), ErrorType.RENAME_FAILED, str(e)))
    
    return success_count, failed


def print_failed_list(failed: list[tuple[Path, str, ErrorType, str]]):
    """打印失败列表，显示明确的错误类型"""
    if not failed:
        return
    
    print(f"\n失败: {len(failed)} 个文件")
    print("-" * 100)
    
    errors_by_type = {}
    for old_path, new_name, error_type, message in failed:
        if error_type not in errors_by_type:
            errors_by_type[error_type] = []
        errors_by_type[error_type].append((old_path, new_name, message))
    
    for error_type, items in errors_by_type.items():
        print(f"\n【错误类型: {error_type.value}】")
        for old_path, new_name, message in items:
            print(f"  - {old_path.name} -> {new_name}")
            if message:
                print(f"    详细信息: {message}")


def main():
    parser = argparse.ArgumentParser(
        description='批量文件重命名工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例:
  python3 batch_rename.py /path/to/folder "2025-活动-{n}.{ext}"
  python3 batch_rename.py /path/to/folder "照片-{n}" --start 100 --pad 4
  python3 batch_rename.py /path/to/folder "{date}-{n}.{ext}"
  python3 batch_rename.py /path/to/folder "文件-{n}" --conflict overwrite
  python3 batch_rename.py /path/to/folder "文件-{n}" --include-hidden

占位符说明:
  {n}   - 序号 (必需，会根据--pad参数补零)
  {ext} - 原文件扩展名 (不含点号)
  {date} - 文件修改日期 (格式: YYYY-MM-DD)

扩展名处理规则:
  - 模板中包含 {ext} 占位符时，完全按照模板生成文件名
  - 模板中不包含 {ext} 占位符时，自动在末尾添加原扩展名（带点号）

冲突处理策略:
  skip        - 跳过冲突文件（默认）
  overwrite   - 覆盖已存在的文件
  auto-rename - 自动重命名（添加 _1, _2 等后缀）
        '''
    )
    
    parser.add_argument('folder', help='目标文件夹路径')
    parser.add_argument('template', help='命名模板 (必须包含 {n} 占位符)')
    parser.add_argument('--start', type=int, default=1, help='起始序号 (默认: 1)')
    parser.add_argument('--pad', type=int, default=3, help='序号补零位数 (默认: 3)')
    parser.add_argument('--force', action='store_true', help='跳过确认，直接执行')
    parser.add_argument('--include-hidden', action='store_true', help='包含隐藏文件')
    parser.add_argument(
        '--conflict', 
        choices=['skip', 'overwrite', 'auto-rename'],
        default='skip',
        help='重名冲突处理策略 (默认: skip)'
    )
    
    args = parser.parse_args()
    
    folder_path = Path(args.folder).resolve()
    
    if not folder_path.exists():
        print(f"错误 [{ErrorType.FOLDER_NOT_FOUND.value}]: 文件夹不存在: {folder_path}")
        sys.exit(1)
    
    if not folder_path.is_dir():
        print(f"错误 [{ErrorType.NOT_A_DIRECTORY.value}]: 路径不是文件夹: {folder_path}")
        sys.exit(1)
    
    if '{n}' not in args.template:
        print(f"错误 [{ErrorType.MISSING_SEQUENCE_PLACEHOLDER.value}]: 模板中必须包含 {{n}} 占位符，否则所有文件将使用相同名称！")
        print(f"当前模板: {args.template}")
        sys.exit(1)
    
    try:
        conflict_strategy = ConflictStrategy(args.conflict)
    except ValueError:
        print(f"错误 [{ErrorType.INVALID_TEMPLATE.value}]: 无效的冲突处理策略: {args.conflict}")
        sys.exit(1)
    
    files = get_target_files(folder_path, include_hidden=args.include_hidden)
    
    if not files:
        print(f"错误 [{ErrorType.EMPTY_FOLDER.value}]: 文件夹为空或没有符合条件的文件: {folder_path}")
        if args.include_hidden:
            print("提示: 已启用 --include-hidden 选项，但仍未找到文件")
        else:
            print("提示: 使用 --include-hidden 选项可以包含隐藏文件")
        sys.exit(1)
    
    preview_list = generate_preview(
        files, 
        args.template, 
        args.start, 
        args.pad,
        conflict_strategy
    )
    print_preview(preview_list)
    
    if args.force:
        execute = True
    else:
        execute = confirm_execution()
    
    if execute:
        print("\n正在执行重命名...")
        success_count, failed = execute_rename(preview_list, conflict_strategy)
        
        print("\n" + "=" * 100)
        print("执行结果")
        print("=" * 100)
        print(f"成功: {success_count} 个文件")
        
        if failed:
            print_failed_list(failed)
        else:
            print("\n所有文件重命名成功！")
    else:
        print("\n操作已取消")


if __name__ == '__main__':
    main()
