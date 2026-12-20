import java.util.*;

public final class InvoiceTest {
    public static void main(String[] args) {
        Object actual0 = Invoice.total(100,0,10);
        if (!Objects.equals(actual0, 90)) {
            throw new AssertionError("Invoice case 0: expected " + 90 + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
