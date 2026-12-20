final class Coupon {
    static int net(int goods, int voucher, int service) {
        return Pricing.discount(goods - voucher + service);
    }
}
