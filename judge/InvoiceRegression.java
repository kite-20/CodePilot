import java.util.*;

public final class InvoiceRegression {
    public static void main(String[] args) {
        Object actual0 = Invoice.total(100,20,10);
        if (!Objects.equals(actual0, 74)) {
            throw new AssertionError("Invoice case 0: expected " + 74 + ", got " + actual0);
        }
        Object actual1 = Invoice.total(1,1,2);
        if (!Objects.equals(actual1, 2)) {
            throw new AssertionError("Invoice case 1: expected " + 2 + ", got " + actual1);
        }
        Object actual2 = Invoice.total(9,2,1);
        if (!Objects.equals(actual2, 6)) {
            throw new AssertionError("Invoice case 2: expected " + 6 + ", got " + actual2);
        }
        System.out.println("PASS regression");
    }
}
