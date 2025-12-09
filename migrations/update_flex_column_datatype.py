#!/usr/bin/env python3
"""
数据库迁移脚本：更新flex_column表中的data_type字段
将原有的'number'类型更新为'decimal'类型，并支持新的数据类型
"""

import sys
import os

# 添加项目根目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from extensions import db
from modules.machine_baseline.models import FlexColumn

def migrate_data_types():
    """
    迁移数据类型：
    - 将现有的'number'类型改为'decimal'
    - 确保所有记录都有有效的数据类型
    """
    # 获取所有flex_column记录
    columns = FlexColumn.query.all()
    
    updated_count = 0
    for col in columns:
        # 将旧的'number'类型更新为'decimal'
        if col.data_type == 'number':
            col.data_type = 'decimal'
            updated_count += 1
        # 如果data_type为空或无效，则设置为默认值'text'
        elif not col.data_type or col.data_type not in ['text', 'integer', 'decimal', 'percent']:
            col.data_type = 'text'
            updated_count += 1
    
    # 提交更改
    db.session.commit()
    print(f"数据类型迁移完成，更新了 {updated_count} 条记录。")
    print("支持的数据类型: text (文本), integer (整数), decimal (小数), percent (百分数)")

def check_migration_needed():
    """
    检查是否需要迁移数据类型
    """
    # 检查是否有'number'类型的记录
    number_count = FlexColumn.query.filter_by(data_type='number').count()
    
    # 检查是否有无效的data_type记录
    invalid_count = FlexColumn.query.filter(
        db.or_(
            FlexColumn.data_type.is_(None),
            ~FlexColumn.data_type.in_(['text', 'integer', 'decimal', 'percent', 'number'])
        )
    ).count()
    
    return number_count > 0 or invalid_count > 0

if __name__ == '__main__':
    try:
        # 使用应用工厂模式创建应用实例
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from app import create_app
        
        app = create_app()
        
        with app.app_context():
            if check_migration_needed():
                print("检测到需要迁移的数据类型，开始迁移...")
                migrate_data_types()
            else:
                print("无需迁移，所有数据类型已是最新。")
    except ImportError as e:
        print(f"导入错误: {e}")
        print("请确保在项目根目录下运行此脚本")
        sys.exit(1)
    except Exception as e:
        print(f"迁移过程中发生错误: {e}")
        sys.exit(1)