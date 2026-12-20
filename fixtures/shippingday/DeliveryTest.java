import java.util.*;

public final class DeliveryTest {
    public static void main(String[] args) {
        Object actual0 = Delivery.label(6,false);
        if (!Objects.equals(actual0, "Hold")) {
            throw new AssertionError("Delivery case 0: expected " + "Hold" + ", got " + actual0);
        }
        System.out.println("PASS original");
    }
}
