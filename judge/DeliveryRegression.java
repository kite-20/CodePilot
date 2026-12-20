import java.util.*;

public final class DeliveryRegression {
    public static void main(String[] args) {
        Object actual0 = Delivery.label(5,false);
        if (!Objects.equals(actual0, "Ship")) {
            throw new AssertionError("Delivery case 0: expected " + "Ship" + ", got " + actual0);
        }
        Object actual1 = Delivery.label(1,false);
        if (!Objects.equals(actual1, "Ship")) {
            throw new AssertionError("Delivery case 1: expected " + "Ship" + ", got " + actual1);
        }
        Object actual2 = Delivery.label(3,true);
        if (!Objects.equals(actual2, "Hold")) {
            throw new AssertionError("Delivery case 2: expected " + "Hold" + ", got " + actual2);
        }
        Object actual3 = Delivery.label(6,false);
        if (!Objects.equals(actual3, "Hold")) {
            throw new AssertionError("Delivery case 3: expected " + "Hold" + ", got " + actual3);
        }
        Object actual4 = Delivery.label(7,false);
        if (!Objects.equals(actual4, "Hold")) {
            throw new AssertionError("Delivery case 4: expected " + "Hold" + ", got " + actual4);
        }
        System.out.println("PASS regression");
    }
}
