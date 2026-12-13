package com.largelunch.infra.auth;

import com.largelunch.common.error.BizException;
import com.largelunch.domain.auth.Credentials.Purpose;
import org.springframework.mail.MailException;
import org.springframework.mail.SimpleMailMessage;
import org.springframework.mail.javamail.JavaMailSender;
import org.springframework.stereotype.Component;

@Component
public final class EmailCodeSender {
    private final JavaMailSender sender;
    private final AuthSettings settings;

    public EmailCodeSender(JavaMailSender sender, AuthSettings settings) {
        this.sender = sender;
        this.settings = settings;
    }

    public void send(String email, Purpose purpose, String code) {
        var message = new SimpleMailMessage();
        message.setFrom(settings.mailFrom);
        message.setTo(email);
        message.setSubject("Large Lunch Model | " + purpose.name());
        message.setText(
                "Your verification code is "
                        + code
                        + ". It expires in 10 minutes. Do not share it.");
        try {
            sender.send(message);
        } catch (MailException e) {
            throw new BizException(
                    503, "EMAIL_DELIVERY_UNAVAILABLE", "Unable to send verification code");
        }
    }
}
