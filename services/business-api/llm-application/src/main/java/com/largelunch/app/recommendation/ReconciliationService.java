package com.largelunch.app.recommendation;

import com.largelunch.common.error.BizException;
import com.largelunch.infra.recommendation.AdmissionLedger;
import com.largelunch.infra.recommendation.ReconciliationMapper;
import com.largelunch.infra.recommendation.ReconciliationMapper.ReceiptDO;
import java.util.List;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;

@Service
public class ReconciliationService {
    private final AdmissionLedger ledger;
    private final ReconciliationMapper receipts;

    public ReconciliationService(AdmissionLedger ledger, ReconciliationMapper receipts) {
        this.ledger = ledger;
        this.receipts = receipts;
    }

    public List<String> pending() {
        return ledger.unsettledIds();
    }

    @Transactional(isolation = Isolation.READ_COMMITTED)
    public void resolve(long actor, String id, String evidence, int input, int output) {
        var receipt = new ReceiptDO(id, actor, evidence, input, output);
        if (!ledger.lockUnsettled(id)) {
            if (receipt.equals(receipts.selectById(id))) return;
            throw new BizException(
                    409, "USAGE_CONFLICT", "No unresolved charge or conflicting evidence");
        }
        ledger.settle(id, input, output);
        receipts.insert(receipt);
    }
}
