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
import os
import re
from datetime import datetime
from pathlib import Path


def get_file_modification_date(file_path: Path) -> str:
    """获取文件修改日期，格式为 YYYY-MM-DD"""
    timestamp = file_path.stat().st_mtime
    return datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d')


def parse_template(template: str, sequence: int, original_ext: str, mod_date: str, pad_digits: int) -> str:
    """解析命名模板，替换占位符"""
    result = template
    
    result = result.replace('{n}', str(sequence).zfill(pad_digits))
    result = result.replace('{ext}', original_ext.lstrip('.'))
    
    if '{date}' in result:
        result = result.replace('{date}', mod_date)
    
    return result


def get_target_files(folder_path: Path) -> list[Path]:
    """获取目标文件夹中的所有文件（排除文件夹），按名称排序"""
    files = []
    for item in folder_path.iterdir():
        if item.is_file() and not item.name.startswith('.'):
            files.append(item)
    
    files.sort(key=lambda f: f.name.lower())
    return files


def generate_preview(files: list[Path], template: str, start_num: int, pad_digits: int) -> list[tuple[Path, str]]:
    """生成重命名预览清单"""
    preview_list = []
    
    for idx, file_path in enumerate(files):
        sequence = start_num + idx
        original_ext = file_path.suffix
        mod_date = get_file_modification_date(file_path)
        
        new_name = parse_template(template, sequence, original_ext, mod_date, pad_digits)
        
        if not '.' in new_name and original_ext:
            new_name = new_name + original_ext
        
        preview_list.append((file_path, new_name))
    
    return preview_list


def print_preview(preview_list: list[tuple[Path, str]]):
    """打印预览清单"""
    print("\n" + "=" * 80)
    print("重命名预览清单")
    print("=" * 80)
    
    for idx, (old_path, new_name) in enumerate(preview_list, 1):
        print(f"\n{idx}. 原文件名: {old_path.name}")
        print(f"   新文件名: {new_name}")
    
    print("\n" + "=" * 80)
    print(f"共 {len(preview_list)} 个文件将被重命名")
    print("=" * 80)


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


def execute_rename(preview_list: list[tuple[Path, str]]) -> tuple[int, list[str]]:
    """执行重命名操作，返回成功数量和失败列表"""
    success_count = 0
    failed = []
    
    for old_path, new_name in preview_list:
        try:
            new_path = old_path.parent / new_name
            
            if new_path.exists():
                failed.append(f"{old_path.name} -> {new_name} (目标文件已存在)")
                continue
            
            old_path.rename(new_path)
            success_count += 1
        except Exception as e:
            failed.append(f"{old_path.name} -> {new_name} (错误: {e})")
    
    return success_count, failed


def main():
    parser = argparse.ArgumentParser(
        description='批量文件重命名工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例:
  python batch_rename.py /path/to/folder "photo-{n}.{ext}"
  python batch_rename.py /path/to/folder "2025-活动-{n}.{ext}" --start 1 --pad 3
  python batch_rename.py /path/to/folder "{date}-{n}.{ext}"

占位符说明:
  {n}   - 序号 (会根据--pad参数补零)
  {ext} - 原文件扩展名 (不含点号)
  {date} - 文件修改日期 (格式: YYYY-MM-DD)
        '''
    )
    
    parser.add_argument('folder', help='目标文件夹路径')
    parser.add_argument('template', help='命名模板 (使用 {n}, {ext}, {date} 作为占位符)')
    parser.add_argument('--start', type=int, default=1, help='起始序号 (默认: 1)')
    parser.add_argument('--pad', type=int, default=3, help='序号补零位数 (默认: 3)')
    parser.add_argument('--force', action='store_true', help='跳过确认，直接执行')
    
    args = parser.parse_args()
    
    folder_path = Path(args.folder).resolve()
    
    if not folder_path.exists():
        print(f"错误: 文件夹不存在: {folder_path}")
        return
    
    if not folder_path.is_dir():
        print(f"错误: 路径不是文件夹: {folder_path}")
        return
    
    if '{n}' not in args.template:
        print("警告: 模板中未包含 {n} 占位符，所有文件将使用相同名称！")
    
    files = get_target_files(folder_path)
    
    if not files:
        print(f"文件夹为空: {folder_path}")
        return
    
    preview_list = generate_preview(files, args.template, args.start, args.pad)
    print_preview(preview_list)
    
    if args.force:
        execute = True
    else:
        execute = confirm_execution()
    
    if execute:
        print("\n正在执行重命名...")
        success_count, failed = execute_rename(preview_list)
        
        print("\n" + "=" * 80)
        print("执行结果")
        print("=" * 80)
        print(f"成功: {success_count} 个文件")
        
        if failed:
            print(f"\n失败: {len(failed)} 个文件")
            for f in failed:
                print(f"  - {f}")
        else:
            print("\n所有文件重命名成功！")
    else:
        print("\n操作已取消")


if __name__ == '__main__':
    main()
