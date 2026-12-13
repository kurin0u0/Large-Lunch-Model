package com.largelunch;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;

import com.tngtech.archunit.core.importer.ClassFileImporter;
import com.tngtech.archunit.core.importer.ImportOption;
import org.junit.jupiter.api.Test;

class ArchitectureTest {
    @Test
    void moduleBoundaries() {
        var classes =
                new ClassFileImporter()
                        .withImportOption(new ImportOption.DoNotIncludeTests())
                        .importPackages("com.largelunch");
        noClasses()
                .that()
                .resideInAPackage("..interfaces..")
                .should()
                .dependOnClassesThat()
                .resideInAnyPackage(
                        "..infra..", "org.springframework.jdbc..", "org.apache.ibatis..")
                .check(classes);
        noClasses()
                .that()
                .resideInAPackage("..domain..")
                .should()
                .dependOnClassesThat()
                .resideInAnyPackage(
                        "org.springframework..", "..infra..", "..app..", "..interfaces..")
                .check(classes);
        noClasses()
                .that()
                .resideInAPackage("com.largelunch.common..")
                .should()
                .dependOnClassesThat()
                .resideInAnyPackage(
                        "com.largelunch.domain..",
                        "com.largelunch.infra..",
                        "com.largelunch.app..",
                        "com.largelunch.interfaces..")
                .check(classes);
        noClasses()
                .that()
                .resideInAPackage("..catalog..")
                .should()
                .dependOnClassesThat()
                .resideInAnyPackage("com.largelunch..auth..")
                .check(classes);
    }
}
