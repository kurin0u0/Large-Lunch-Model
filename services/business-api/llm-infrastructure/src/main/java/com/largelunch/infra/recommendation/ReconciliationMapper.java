package com.largelunch.infra.recommendation;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface ReconciliationMapper extends BaseMapper<ReconciliationMapper.ReceiptDO> {
    @TableName("ai_reconciliation")
    record ReceiptDO(
            @TableId(type = IdType.INPUT) String requestId,
            long actorId,
            String evidenceRef,
            int inputTokens,
            int outputTokens) {}
}
