#import <Foundation/Foundation.h>
#import <Vision/Vision.h>
#import <AppKit/AppKit.h>

static NSInteger countPriceTokens(NSArray<NSString *> *lines) {
    NSRegularExpression *re = [NSRegularExpression
        regularExpressionWithPattern:@"(?:\\$\\s*\\d+(?:\\.\\d{1,2})?|\\b\\d{1,3}\\.\\d{2}\\b|\\d+\\s*刀)"
        options:0 error:nil];
    NSInteger total = 0;
    for (NSString *line in lines) {
        total += [re numberOfMatchesInString:line options:0 range:NSMakeRange(0, line.length)];
    }
    return total;
}

static NSDictionary *ocrImage(NSDictionary *job) {
    NSString *imgPath = job[@"path"];
    NSString *imgId = job[@"menu_image_id"];
    NSString *branchId = job[@"branch_id"];

    @autoreleasepool {
        NSImage *img = [[NSImage alloc] initWithContentsOfFile:imgPath];
        if (!img) {
            return @{
                @"menu_image_id": imgId, @"branch_id": branchId,
                @"ok": @NO, @"error": @"Failed to load NSImage",
                @"line_count": @0, @"char_count": @0, @"price_token_count": @0, @"lines": @[]
            };
        }
        CGImageRef cgImage = [img CGImageForProposedRect:NULL context:nil hints:nil];
        if (!cgImage) {
            return @{
                @"menu_image_id": imgId, @"branch_id": branchId,
                @"ok": @NO, @"error": @"Failed to get CGImage",
                @"line_count": @0, @"char_count": @0, @"price_token_count": @0, @"lines": @[]
            };
        }

        VNRecognizeTextRequest *req = [[VNRecognizeTextRequest alloc] init];
        req.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
        req.usesLanguageCorrection = YES;
        req.recognitionLanguages = @[@"zh-Hans", @"zh-Hant", @"en-US"];

        VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithCGImage:cgImage options:@{}];
        NSError *err = nil;
        BOOL ok = [handler performRequests:@[req] error:&err];
        if (!ok || err) {
            return @{
                @"menu_image_id": imgId, @"branch_id": branchId,
                @"ok": @NO, @"error": err ? err.localizedDescription : @"Vision failed",
                @"line_count": @0, @"char_count": @0, @"price_token_count": @0, @"lines": @[]
            };
        }

        NSArray<VNRecognizedTextObservation *> *obs = req.results ?: @[];
        NSArray<VNRecognizedTextObservation *> *sorted = [obs sortedArrayUsingComparator:^NSComparisonResult(VNRecognizedTextObservation *a, VNRecognizedTextObservation *b) {
            CGFloat ay = CGRectGetMidY(a.boundingBox);
            CGFloat by = CGRectGetMidY(b.boundingBox);
            if (fabs(ay - by) > 0.015) {
                return ay > by ? NSOrderedAscending : NSOrderedDescending;
            }
            CGFloat ax = CGRectGetMinX(a.boundingBox);
            CGFloat bx = CGRectGetMinX(b.boundingBox);
            return ax < bx ? NSOrderedAscending : (ax > bx ? NSOrderedDescending : NSOrderedSame);
        }];

        NSMutableArray<NSString *> *lines = [NSMutableArray arrayWithCapacity:sorted.count];
        NSInteger charCount = 0;
        for (VNRecognizedTextObservation *o in sorted) {
            VNRecognizedText *top = [[o topCandidates:1] firstObject];
            if (top) {
                NSString *s = [top.string stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
                if (s.length > 0) {
                    [lines addObject:s];
                    charCount += s.length;
                }
            }
        }
        NSInteger priceCount = countPriceTokens(lines);
        return @{
            @"menu_image_id": imgId, @"branch_id": branchId,
            @"ok": @YES, @"error": [NSNull null],
            @"line_count": @(lines.count), @"char_count": @(charCount),
            @"price_token_count": @(priceCount), @"lines": lines
        };
    }
}

int main(int argc, const char * argv[]) {
    @autoreleasepool {
        if (argc < 3) {
            fprintf(stderr, "Usage: apple_vision_ocr <jobs.json> <output.json>\n");
            return 1;
        }
        NSString *inPath = [NSString stringWithUTF8String:argv[1]];
        NSString *outPath = [NSString stringWithUTF8String:argv[2]];
        NSData *inData = [NSData dataWithContentsOfFile:inPath];
        if (!inData) {
            fprintf(stderr, "Failed to read input file\n");
            return 1;
        }
        NSError *err = nil;
        NSArray<NSDictionary *> *jobs = [NSJSONSerialization JSONObjectWithData:inData options:0 error:&err];
        if (!jobs) {
            fprintf(stderr, "JSON parse error: %s\n", err.localizedDescription.UTF8String);
            return 1;
        }

        NSUInteger total = jobs.count;
        NSMutableArray *results = [NSMutableArray arrayWithCapacity:total];
        for (NSUInteger i = 0; i < total; i++) [results addObject:[NSNull null]];

        NSLock *lock = [[NSLock alloc] init];
        __block NSUInteger completed = 0;

        dispatch_semaphore_t sem = dispatch_semaphore_create(6);
        dispatch_group_t grp = dispatch_group_create();
        dispatch_queue_t q = dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0);

        for (NSUInteger i = 0; i < total; i++) {
            dispatch_semaphore_wait(sem, DISPATCH_TIME_FOREVER);
            dispatch_group_async(grp, q, ^{
                NSDictionary *res = ocrImage(jobs[i]);
                [lock lock];
                results[i] = res;
                completed++;
                if (completed % 100 == 0 || completed == total) {
                    fprintf(stderr, "OCR progress: %lu/%lu\n", (unsigned long)completed, (unsigned long)total);
                }
                [lock unlock];
                dispatch_semaphore_signal(sem);
            });
        }
        dispatch_group_wait(grp, DISPATCH_TIME_FOREVER);

        NSData *outData = [NSJSONSerialization dataWithJSONObject:results options:NSJSONWritingPrettyPrinted error:&err];
        if (!outData || ![outData writeToFile:outPath atomically:YES]) {
            fprintf(stderr, "Failed to write output\n");
            return 1;
        }
        fprintf(stderr, "Done: wrote %lu OCR records\n", (unsigned long)results.count);
    }
    return 0;
}
